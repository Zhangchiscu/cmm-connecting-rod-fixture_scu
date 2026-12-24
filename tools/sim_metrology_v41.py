"""Full 6-DOF Unilateral Contact Equilibrium & Elastic Metrology Error Simulation (V4.1 Reinforced).

Evaluates EVERY measurand required by the lab guide across 360-deg probing angles,
5 Z-depth layers (10%, 30%, 50%, 70%, 90%), and 12 B-face points, under both:
  - Case A: Normal assembly (Steel Key M03 + P02 13mm fingers + P04 2.0N slider + P06/P07 V-stops)
  - Case B: Worst-case gap (P06/P07 have a 0.1 mm gap; only Key + P02 + P04 + friction act)

Outputs exact safety factors (slip, roll, pitch, yaw) and induced micron errors
for Steel (E=140 GPa, powder-metallurgy iron) and worst-case Aluminum (E=70 GPa).
"""
import math
from pathlib import Path
import numpy as np
from scipy.optimize import linprog
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
OUT_PNG = ROOT / "cad" / "review" / "sim_metrology_v41.png"

# --- Geometry (mm) from frozen V4.1 ---
S_X, L_X, Y_C = 39.0, 71.0, 42.5
S_R, L_R = 3.5, 6.0
S_OD_R, L_OD_R = 5.25, 8.0
RING_Z1, RING_Z2 = 6.5, 15.5
WEB_Z1, WEB_Z2 = 8.0, 14.0
WEB_Y1, WEB_Y2 = 40.0, 45.0
KEY_X1, KEY_X2 = 50.5, 60.5
P02_X1, P02_X2 = 47.5, 60.5
P04_X = 55.5
CLAMP_Z = 10.25
CG = np.array([57.74, 42.5, 11.0])

# Physical parameters
VOL_MM3 = 1797.3
RHO_STEEL = 7.2e-6     # kg/mm^3 (powder-metallurgy steel ~7.2 g/cm^3)
WEIGHT_N = VOL_MM3 * RHO_STEEL * 9.81  # ~0.127 N
F_CLAMP = 2.0          # N (spring k=0.5 N/mm, preload 4 mm)
F_PROBE = 0.20         # N (conservative max CMM probing/scanning force)
MU_STEEL = 0.18        # conservative friction coeff (metal/PLA)


def check_6dof_equilibrium(load_pt, load_vec, use_v_stops=True, mu=MU_STEEL, f_clamp=F_CLAMP):
    """Find max load multiplier lambda >= 0 (safety factor) such that 6-DOF static
    equilibrium holds with unilateral contacts (N_i >= 0) and linearized Coulomb friction
    (|f_t1| + |f_t2| <= mu * N_i, conservative inner octagon/diamond).

    Contacts:
      1-4: Four corners of key support patch under web: X in {50.5, 60.5}, Y in {40.0, 45.0}, Z=8.0, n=+Z
      5-6: P02 left & right locating fingers: (47.5, 40.0, 10.25) & (60.5, 40.0, 10.25), n=+Y
      7  : P04 slider contact (fixed normal force = f_clamp in -Y, with friction in X,Z)
      8-9 (if use_v_stops): P06 right V-stop two faces on Large Ring & P07 left V-stop two faces on Small Ring
    """
    # List of passive unilateral contacts: (pos, normal, t1, t2)
    contacts = []
    for kx in (KEY_X1, KEY_X2):
        for ky in (WEB_Y1, WEB_Y2):
            contacts.append((np.array([kx, ky, WEB_Z1]), np.array([0., 0., 1.]),
                             np.array([1., 0., 0.]), np.array([0., 1., 0.])))
    for px in (P02_X1, P02_X2):
        contacts.append((np.array([px, WEB_Y1, CLAMP_Z]), np.array([0., 1., 0.]),
                         np.array([1., 0., 0.]), np.array([0., 0., 1.])))
    if use_v_stops:
        # P06 right 120-deg V-stop (normals pointing inward at +-30 deg from -X)
        for sgn in (+1, -1):
            ang = math.radians(30.0 * sgn)
            n = np.array([-math.cos(ang), -math.sin(ang), 0.0])
            pt = np.array([L_X + L_OD_R * math.cos(ang), Y_C + L_OD_R * math.sin(ang), CLAMP_Z])
            t1 = np.array([-n[1], n[0], 0.0])
            t2 = np.array([0., 0., 1.0])
            contacts.append((pt, n, t1, t2))
        # P07 left 120-deg V-stop (normals pointing inward at +-30 deg from +X)
        for sgn in (+1, -1):
            ang = math.radians(30.0 * sgn)
            n = np.array([math.cos(ang), -math.sin(ang), 0.0])
            pt = np.array([S_X - S_OD_R * math.cos(ang), Y_C + S_OD_R * math.sin(ang), CLAMP_Z])
            t1 = np.array([-n[1], n[0], 0.0])
            t2 = np.array([0., 0., 1.0])
            contacts.append((pt, n, t1, t2))

    # Variables: [lambda, (N_i, ft1_p, ft1_m, ft2_p, ft2_m) for each passive contact,
    #             slider_fx_p, slider_fx_m, slider_fz_p, slider_fz_m]
    # Note: slider normal force in -Y is bounded by [0, f_clamp] if rod lifts off?
    # No, slider is spring-loaded so normal force = f_clamp (constant in -Y at small deflection).
    n_c = len(contacts)
    n_vars = 1 + 5 * n_c + 4

    # Maximize lambda -> minimize -lambda
    c = np.zeros(n_vars)
    c[0] = -1.0

    # 6 equilibrium equations: sum(F) = 0, sum(M about CG) = 0
    # Known external forces: gravity (0, 0, -WEIGHT_N) at CG, slider normal (0, -f_clamp, 0) at (P04_X, WEB_Y2, CLAMP_Z)
    p_slider = np.array([P04_X, WEB_Y2, CLAMP_Z])
    f_known = np.array([0.0, -f_clamp, -WEIGHT_N])
    m_known = np.cross(p_slider - CG, np.array([0.0, -f_clamp, 0.0]))

    A_eq = np.zeros((6, n_vars))
    b_eq = np.zeros(6)
    b_eq[:3] = -f_known
    b_eq[3:] = -m_known

    # Column 0: lambda * load_vec at load_pt
    A_eq[:3, 0] = load_vec
    A_eq[3:, 0] = np.cross(load_pt - CG, load_vec)

    # Passive contacts
    A_ub_rows = []
    b_ub_rows = []
    for i, (pt, n, t1, t2) in enumerate(contacts):
        idx = 1 + 5 * i
        r = pt - CG
        for j, vec in enumerate((n, t1, -t1, t2, -t2)):
            A_eq[:3, idx + j] = vec
            A_eq[3:, idx + j] = np.cross(r, vec)
        # Friction cone (conservative L1 diamond: |ft1| + |ft2| <= mu * N_i)
        row = np.zeros(n_vars)
        row[idx] = -mu
        row[idx + 1:idx + 5] = 1.0
        A_ub_rows.append(row)
        b_ub_rows.append(0.0)

    # Slider friction (fx, fz) bounded by |fx| + |fz| <= mu * f_clamp
    s_idx = 1 + 5 * n_c
    r_s = p_slider - CG
    for j, vec in enumerate((np.array([1., 0., 0.]), np.array([-1., 0., 0.]),
                             np.array([0., 0., 1.]), np.array([0., 0., -1.]))):
        A_eq[:3, s_idx + j] = vec
        A_eq[3:, s_idx + j] = np.cross(r_s, vec)
    row = np.zeros(n_vars)
    row[s_idx:s_idx + 4] = 1.0
    A_ub_rows.append(row)
    b_ub_rows.append(mu * f_clamp)

    # Cap lambda at 50.0 (for unbounded rigid-lock directions)
    bounds = [(0.0, 50.0)] + [(0.0, None)] * (n_vars - 1)
    res = linprog(c, A_ub=np.array(A_ub_rows), b_ub=np.array(b_ub_rows),
                  A_eq=A_eq, b_eq=b_eq, bounds=bounds, method="highs")
    if not res.success:
        return 0.0
    return float(res.x[0])


def elastic_deformations(E_mpa=140000.0):
    """Compute worst-case elastic deformations (in um) under F_CLAMP=2.0 N and F_PROBE=0.2 N."""
    # 1. Thin-ring radial ovalization under single-point radial probe force F_PROBE=0.2 N
    #    Castigliano formula for circular ring of mean radius Rm, thickness t, height h:
    #    delta_r = 0.1488 * F * Rm^3 / (E * I), I = h * t^3 / 12
    #    (For supported ring at one end, coefficient is <= 0.1488)
    def ring_oval_um(r_in, r_out, h, F):
        t = r_out - r_in
        Rm = (r_in + r_out) / 2.0
        I = h * (t**3) / 12.0
        return (0.1488 * F * (Rm**3) / (E_mpa * I)) * 1000.0

    oval_small = ring_oval_um(S_R, S_OD_R, 9.0, F_PROBE)
    oval_large = ring_oval_um(L_R, L_OD_R, 9.0, F_PROBE)

    # 2. Web lateral bending under 2.0 N 3-point clamping (span L=13 mm, b=6 mm, h_y=5 mm)
    #    delta_web = F * L^3 / (48 * E * I_z), I_z = 6 * 5^3 / 12 = 62.5 mm^4
    I_z = 6.0 * (5.0**3) / 12.0
    web_clamp_bend_um = (F_CLAMP * (13.0**3) / (48.0 * E_mpa * I_z)) * 1000.0
    #    Web axial compression across width 5 mm (area ~ 6*3.5=21 mm^2)
    web_comp_um = (F_CLAMP * 5.0 / (E_mpa * 21.0)) * 1000.0

    # 3. Cantilever bending of bore end under 0.2 N horizontal Y probe force
    #    Small bore overhang from left P02 finger (47.5 - 39.0 = 8.5 mm)
    #    Large bore overhang from right P02 finger (71.0 - 60.5 = 10.5 mm)
    cant_small_y_um = (F_PROBE * (8.5**3) / (3.0 * E_mpa * I_z)) * 1000.0
    cant_large_y_um = (F_PROBE * (10.5**3) / (3.0 * E_mpa * I_z)) * 1000.0

    # 4. Cantilever bending in Z under 0.2 N B-face probe force at X=45 (5.5 mm outside key 50.5)
    I_y = 5.0 * (6.0**3) / 12.0  # 90 mm^4
    b_face_deflect_um = (F_PROBE * (5.5**3) / (3.0 * E_mpa * I_y)) * 1000.0

    # 5. Angular deflection of small bore axis under 0.2 N probe force -> perpendicularity impact
    #    Slope theta = F * L^2 / (2 * E * I_z) -> projected over 9 mm bore height
    theta_small = F_PROBE * (8.5**2) / (2.0 * E_mpa * I_z)
    perp_deflect_um = theta_small * 9.0 * 1000.0

    return {
        "oval_small_um": oval_small,
        "oval_large_um": oval_large,
        "web_clamp_bend_um": web_clamp_bend_um,
        "web_comp_um": web_comp_um,
        "cant_small_y_um": cant_small_y_um,
        "cant_large_y_um": cant_large_y_um,
        "b_face_deflect_um": b_face_deflect_um,
        "perp_deflect_um": perp_deflect_um,
    }


def main():
    angles_deg = np.arange(0, 360, 5)
    # 5 depth layers (10%, 30%, 50%, 70%, 90% of 9 mm bore height)
    z_layers = [RING_Z1 + f * (RING_Z2 - RING_Z1) for f in (0.1, 0.3, 0.5, 0.7, 0.9)]

    sf_small_A, sf_small_B = [], []
    sf_large_A, sf_large_B = [], []
    worst_small_A = (999, 0, 0)
    worst_small_B = (999, 0, 0)
    worst_large_A = (999, 0, 0)
    worst_large_B = (999, 0, 0)

    for ang in angles_deg:
        rad = math.radians(ang)
        fvec = np.array([F_PROBE * math.cos(rad), F_PROBE * math.sin(rad), 0.0])
        min_sA = min_sB = min_lA = min_lB = 999.0
        for z in z_layers:
            pt_s = np.array([S_X + S_R * math.cos(rad), Y_C + S_R * math.sin(rad), z])
            pt_l = np.array([L_X + L_R * math.cos(rad), Y_C + L_R * math.sin(rad), z])
            sA = check_6dof_equilibrium(pt_s, fvec, use_v_stops=True)
            sB = check_6dof_equilibrium(pt_s, fvec, use_v_stops=False)
            lA = check_6dof_equilibrium(pt_l, fvec, use_v_stops=True)
            lB = check_6dof_equilibrium(pt_l, fvec, use_v_stops=False)
            if sA < min_sA: min_sA = sA
            if sB < min_sB: min_sB = sB
            if lA < min_lA: min_lA = lA
            if lB < min_lB: min_lB = lB
            if sA < worst_small_A[0]: worst_small_A = (sA, ang, z)
            if sB < worst_small_B[0]: worst_small_B = (sB, ang, z)
            if lA < worst_large_A[0]: worst_large_A = (lA, ang, z)
            if lB < worst_large_B[0]: worst_large_B = (lB, ang, z)
        sf_small_A.append(min_sA)
        sf_small_B.append(min_sB)
        sf_large_A.append(min_lA)
        sf_large_B.append(min_lB)

    # B-face 12 dispersed points (X in 45..61, Y in 40.8..44.2, Z=14.0, downward -Z)
    worst_b_A = worst_b_B = 999.0
    for bx in np.linspace(45.0, 61.0, 6):
        for by in (40.8, 44.2):
            pt_b = np.array([bx, by, WEB_Z2])
            f_b = np.array([0.0, 0.0, -F_PROBE])
            worst_b_A = min(worst_b_A, check_6dof_equilibrium(pt_b, f_b, use_v_stops=True))
            worst_b_B = min(worst_b_B, check_6dof_equilibrium(pt_b, f_b, use_v_stops=False))

    # Elastic deformations
    el_steel = elastic_deformations(140000.0)
    el_alum = elastic_deformations(70000.0)

    print("=== 6-DOF RIGID-BODY STABILITY (Min Safety Factor vs 0.20 N Probe Force) ===")
    print(f"Small Bore Ø7 (Case A: V-stops engaged): min SF = {worst_small_A[0]:.2f}x at {worst_small_A[1]} deg, Z={worst_small_A[2]:.1f} mm")
    print(f"Small Bore Ø7 (Case B: V-stops 0.1 gap): min SF = {worst_small_B[0]:.2f}x at {worst_small_B[1]} deg, Z={worst_small_B[2]:.1f} mm")
    print(f"Large Bore Ø12(Case A: V-stops engaged): min SF = {worst_large_A[0]:.2f}x at {worst_large_A[1]} deg, Z={worst_large_A[2]:.1f} mm")
    print(f"Large Bore Ø12(Case B: V-stops 0.1 gap): min SF = {worst_large_B[0]:.2f}x at {worst_large_B[1]} deg, Z={worst_large_B[2]:.1f} mm")
    print(f"B-Face 12 pts (Case A / Case B)        : min SF = {worst_b_A:.2f}x / {worst_b_B:.2f}x")
    print("\n=== ELASTIC DEFORMATION ERROR BUDGET (um) ===")
    for label, el in [("Powder-Metallurgy Steel (E=140 GPa)", el_steel), ("Worst-Case Aluminum (E=70 GPa)", el_alum)]:
        print(f"--- {label} ---")
        for k, v in el.items():
            print(f"  {k:22}: {v:.4f} um")

    # Plot summary figure
    fig = plt.figure(figsize=(12, 5))
    ax1 = fig.add_subplot(121, projection="polar")
    rads = np.radians(np.append(angles_deg, 360))
    ax1.plot(rads, np.append(sf_small_A, sf_small_A[0]), label="Ø7 Case A (V-stops)", lw=2, color="#1f77b4")
    ax1.plot(rads, np.append(sf_large_A, sf_large_A[0]), label="Ø12 Case A (V-stops)", lw=2, color="#2ca02c")
    ax1.plot(rads, np.append(sf_small_B, sf_small_B[0]), "--", label="Ø7 Case B (no V-stop)", lw=1.6, color="#ff7f0e")
    ax1.plot(rads, np.append(sf_large_B, sf_large_B[0]), "--", label="Ø12 Case B (no V-stop)", lw=1.6, color="#d62728")
    ax1.plot(rads, np.ones_like(rads), "k:", lw=1.2, label="SF = 1.0 (Slip/Lift)")
    ax1.set_ylim(0, 10)
    ax1.set_title("6-DOF Stability Safety Factor (F_probe=0.2N)", pad=14)
    ax1.legend(loc="lower left", bbox_to_anchor=(-0.22, -0.22), fontsize=8, ncol=2)

    ax2 = fig.add_subplot(122)
    items = ["Ø7 Dia\n(6 um)", "Ø12 Dia\n(9 um)", "Spacing\n(30 um)", "Ø7 Rnd\n(1.5 um)", "Ø12 Rnd\n(1.5 um)", "Cylindr.\n(2.5 um)", "Perp B\n(50 um)"]
    tols = [6.0, 9.0, 30.0, 1.5, 1.5, 2.5, 50.0]
    errs_steel = [
        el_steel["oval_small_um"] + el_steel["cant_small_y_um"],
        el_steel["oval_large_um"] + el_steel["cant_large_y_um"],
        el_steel["cant_small_y_um"] + el_steel["cant_large_y_um"],
        el_steel["oval_small_um"],
        el_steel["oval_large_um"],
        max(el_steel["oval_small_um"], el_steel["oval_large_um"]) + el_steel["cant_large_y_um"],
        el_steel["perp_deflect_um"] + el_steel["b_face_deflect_um"],
    ]
    pct_steel = [100.0 * e / t for e, t in zip(errs_steel, tols)]
    bars = ax2.bar(items, pct_steel, color="#2b6cb0")
    ax2.axhline(10.0, color="r", linestyle="--", lw=1.2, label="10% Tolerance Limit")
    for b, e, p in zip(bars, errs_steel, pct_steel):
        ax2.text(b.get_x() + b.get_width() / 2, p + 0.15, f"{e:.3f}um\n({p:.2f}%)", ha="center", va="bottom", fontsize=7.5)
    ax2.set_ylabel("Induced Elastic Error (% of Tolerance)")
    ax2.set_title("Fixture-Induced Elastic Error vs Tolerance (Steel)")
    ax2.set_ylim(0, 12)
    ax2.legend()
    plt.tight_layout()
    plt.savefig(OUT_PNG, dpi=150)
    print(f"\nSaved simulation plot: {OUT_PNG}")


if __name__ == "__main__":
    main()
