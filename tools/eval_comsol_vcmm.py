"""Virtual CMM Metrology Evaluator for COMSOL Multiphysics 6.3 3D FEM Results.

Reads the 133 real 3D FEM probe-point displacements exported by ComsolVCMM.java
(57,423 DOFs, 11,810 quadratic tets) and applies the exact GB / Lab-Guide CMM
evaluation algorithms to compute fixture + probing-force induced errors for ALL
6 geometric measurands:
  1. Small Bore Ø7 diameter (3 layers x 3 opposing directions = 9 pairs)
  2. Large Bore Ø12 diameter (3 layers x 3 opposing directions = 9 pairs)
  3. Center Distance (32 +- 0.015 mm, 5-layer 3D fitted axes intersected with B-parallel plane)
  4. Small & Large Bore Roundness (<= 1.5 um, 5 layers x 12 points)
  5. Small & Large Bore Cylindricity (<= 2.5 um, all 5 layers combined in common frame)
  6. Small Bore Perpendicularity to B (⊥ Ø0.05 B, 12-pt fitted B-plane normal + 5-layer axis)
"""
import csv
import math
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
RAW_LOG = ROOT / "cad" / "review" / "comsol_raw.log"
CSV_OUT = ROOT / "cad" / "review" / "comsol_vcmm_points.csv"
PNG_OUT = ROOT / "cad" / "review" / "comsol_vcmm_results.png"

S_CX, L_CX, C_Y = 39.0, 71.0, 42.5


def parse_comsol_rows():
    rows = []
    raw_bytes = RAW_LOG.read_bytes()
    enc = "utf-16" if raw_bytes.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8"
    text = raw_bytes.decode(enc, errors="ignore")
    for line in text.splitlines():
        if line.startswith("VCMM_ROW,"):
            parts = line.strip().split(",")
            idx = int(parts[1])
            fp = float(parts[2])
            x, y, z = float(parts[3]), float(parts[4]), float(parts[5])
            fx, fy, fz = float(parts[6]), float(parts[7]), float(parts[8])
            u, v, w = float(parts[9]), float(parts[10]), float(parts[11])
            if fp < 0.05:
                feat = "BASELINE"
            elif abs(fz + 1.0) < 0.1:
                feat = "B_FACE"
            elif x < 55.0:
                feat = "SMALL_BORE"
            else:
                feat = "LARGE_BORE"
            rows.append({
                "id": idx, "feature": feat, "F_probe_N": fp,
                "x_mm": x, "y_mm": y, "z_mm": z,
                "fx": fx, "fy": fy, "fz": fz,
                "u_um": u, "v_um": v, "w_um": w
            })
    with CSV_OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return rows


def fit_circle_ls(xy):
    """Least-squares circle fit: returns (cx, cy, R, roundness_um)."""
    x, y = xy[:, 0], xy[:, 1]
    A = np.column_stack([2 * x, 2 * y, np.ones_like(x)])
    b = x**2 + y**2
    sol, *_ = np.linalg.lstsq(A, b, rcond=None)
    cx, cy = sol[0], sol[1]
    R = math.sqrt(sol[2] + cx**2 + cy**2)
    r_i = np.hypot(x - cx, y - cy)
    roundness_um = (r_i.max() - r_i.min()) * 1000.0
    return cx, cy, R, roundness_um


def fit_plane_ls(xyz):
    """Fit plane to 3D points; returns (centroid, unit_normal pointing +Z, flatness_um)."""
    c = xyz.mean(axis=0)
    _, _, vt = np.linalg.svd(xyz - c)
    n = vt[-1]
    if n[2] < 0:
        n = -n
    d = (xyz - c) @ n
    flatness_um = (d.max() - d.min()) * 1000.0
    return c, n, flatness_um


def fit_line_3d(pts):
    """Fit 3D line to layer centers; returns (point, unit_dir pointing +Z)."""
    c = pts.mean(axis=0)
    _, _, vt = np.linalg.svd(pts - c)
    v = vt[0]
    if v[2] < 0:
        v = -v
    return c, v


def evaluate_bore(bore_rows, nom_cx, nom_cy, nom_R):
    # Deformed measured coordinates in mm: P' = P + u_mm
    z_vals = sorted(set(round(r["z_mm"], 3) for r in bore_rows))
    layer_centers = []
    layer_roundness = []
    layer_polar = {}
    all_pts = []
    opposing_dia_errs_um = []

    for li, zv in enumerate(z_vals):
        lrows = [r for r in bore_rows if abs(r["z_mm"] - zv) < 0.05]
        pts = np.array([[r["x_mm"] + r["u_um"] * 1e-3,
                         r["y_mm"] + r["v_um"] * 1e-3,
                         r["z_mm"] + r["w_um"] * 1e-3] for r in lrows])
        all_pts.append(pts)
        cx, cy, R, rnd_um = fit_circle_ls(pts[:, :2])
        layer_centers.append([cx, cy, zv])
        layer_roundness.append(rnd_um)

        # Store radial deviations (um) sorted by angle for plotting
        angs = []
        dr_um = []
        for r, p in zip(lrows, pts):
            ang = math.degrees(math.atan2(r["y_mm"] - nom_cy, r["x_mm"] - nom_cx)) % 360.0
            angs.append(ang)
            dr_um.append((math.hypot(p[0] - cx, p[1] - cy) - R) * 1000.0)
        order = np.argsort(angs)
        layer_polar[li + 1] = (np.array(angs)[order], np.array(dr_um)[order])

        # Opposing pairs at layers 1, 3, 5 (indices 0, 2, 4) for 0°, 60°, 120°
        if li in (0, 2, 4):
            by_ang = {}
            for r, p in zip(lrows, pts):
                ang = int(round(math.degrees(math.atan2(r["y_mm"] - nom_cy, r["x_mm"] - nom_cx)) % 360.0)) % 360
                by_ang[ang] = p
            for a in (0, 60, 120):
                p1, p2 = by_ang[a], by_ang[(a + 180) % 360]
                d_meas = np.linalg.norm(p1 - p2)
                opposing_dia_errs_um.append((d_meas - 2.0 * nom_R) * 1000.0)

    all_pts = np.vstack(all_pts)
    layer_centers = np.array(layer_centers)
    axis_pt, axis_dir = fit_line_3d(layer_centers)

    # Cylindricity: distance of all 60 points to the common fitted 3D axis
    vecs = all_pts - axis_pt
    proj = np.outer(vecs @ axis_dir, axis_dir)
    rad_dists = np.linalg.norm(vecs - proj, axis=1)
    cylindricity_um = (rad_dists.max() - rad_dists.min()) * 1000.0

    return {
        "opposing_dia_errs_um": opposing_dia_errs_um,
        "max_abs_dia_err_um": max(abs(e) for e in opposing_dia_errs_um),
        "mean_dia_err_um": float(np.mean(opposing_dia_errs_um)),
        "layer_roundness_um": layer_roundness,
        "max_roundness_um": max(layer_roundness),
        "cylindricity_um": cylindricity_um,
        "axis_pt": axis_pt,
        "axis_dir": axis_dir,
        "layer_centers": layer_centers,
        "layer_polar": layer_polar,
    }


def main():
    rows = parse_comsol_rows()
    small_rows = [r for r in rows if r["feature"] == "SMALL_BORE"]
    large_rows = [r for r in rows if r["feature"] == "LARGE_BORE"]
    b_rows = [r for r in rows if r["feature"] == "B_FACE"]

    res_s = evaluate_bore(small_rows, S_CX, C_Y, 3.5)
    res_l = evaluate_bore(large_rows, L_CX, C_Y, 6.0)

    # B-face datum plane (12 points)
    b_pts = np.array([[r["x_mm"] + r["u_um"] * 1e-3,
                       r["y_mm"] + r["v_um"] * 1e-3,
                       r["z_mm"] + r["w_um"] * 1e-3] for r in b_rows])
    b_c, b_n, b_flat_um = fit_plane_ls(b_pts)

    # Center distance: intersect both 3D axes with common mid-plane (Z = 11.0 parallel to B)
    def intersect_plane(p0, v, pc, n):
        t = np.dot(pc - p0, n) / np.dot(v, n)
        return p0 + t * v

    mid_plane_pt = np.array([55.0, C_Y, 11.0])
    is_pt = intersect_plane(res_s["axis_pt"], res_s["axis_dir"], mid_plane_pt, b_n)
    il_pt = intersect_plane(res_l["axis_pt"], res_l["axis_dir"], mid_plane_pt, b_n)
    spacing_meas = float(np.linalg.norm(il_pt - is_pt))
    spacing_err_um = (spacing_meas - 32.0) * 1000.0

    # Small bore perpendicularity to B (⊥ Ø0.05 B):
    # Angle between small bore axis and B normal projected over H = 9.0 mm bore height
    cos_th = min(1.0, abs(float(np.dot(res_s["axis_dir"], b_n))))
    sin_th = math.sqrt(max(0.0, 1.0 - cos_th**2))
    perp_b_um = 9.0 * sin_th * 1000.0

    print("=== COMSOL 6.3 3D FEM VIRTUAL-CMM EVALUATION (133 Load Cases, 57,423 DOFs) ===")
    print(f"1. Small Bore Ø7 Dia Err (tol 6.0 um)   : max={res_s['max_abs_dia_err_um']:.4f} um (mean={res_s['mean_dia_err_um']:+.4f} um) | {100*res_s['max_abs_dia_err_um']/6.0:.2f}% tol")
    print(f"2. Large Bore Ø12 Dia Err (tol 9.0 um)  : max={res_l['max_abs_dia_err_um']:.4f} um (mean={res_l['mean_dia_err_um']:+.4f} um) | {100*res_l['max_abs_dia_err_um']/9.0:.2f}% tol")
    print(f"3. Center Distance Err (tol 30.0 um)    : {spacing_err_um:+.4f} um (L={spacing_meas:.6f} mm) | {100*abs(spacing_err_um)/30.0:.3f}% tol")
    print(f"4a.Small Bore Roundness (tol 1.5 um)    : max={res_s['max_roundness_um']:.4f} um (layers={[round(x,4) for x in res_s['layer_roundness_um']]}) | {100*res_s['max_roundness_um']/1.5:.2f}% tol")
    print(f"4b.Large Bore Roundness (tol 1.5 um)    : max={res_l['max_roundness_um']:.4f} um (layers={[round(x,4) for x in res_l['layer_roundness_um']]}) | {100*res_l['max_roundness_um']/1.5:.2f}% tol")
    print(f"5a.Small Bore Cylindricity (tol 2.5 um) : {res_s['cylindricity_um']:.4f} um | {100*res_s['cylindricity_um']/2.5:.2f}% tol")
    print(f"5b.Large Bore Cylindricity (tol 2.5 um) : {res_l['cylindricity_um']:.4f} um | {100*res_l['cylindricity_um']/2.5:.2f}% tol")
    print(f"6. Small Bore Perp to B (tol Ø50.0 um)  : {perp_b_um:.4f} um (B-face flatness={b_flat_um:.4f} um) | {100*perp_b_um/50.0:.3f}% tol")

    # Generate 3-panel publication figure
    fig = plt.figure(figsize=(14, 4.6))
    ax1 = fig.add_subplot(131, projection="polar")
    for li in (1, 3, 5):
        angs, dr = res_s["layer_polar"][li]
        rads = np.radians(np.append(angs, angs[0]))
        vals = np.append(dr, dr[0]) * 1000.0  # in nm for readability!
        ax1.plot(rads, vals + 20.0, lw=1.6, label=f"L{li} ({res_s['layer_roundness_um'][li-1]*1000:.1f} nm)")
    ax1.set_title("COMSOL Ø7 False Roundness\n(nm, +20nm offset)", pad=12, fontsize=10)
    ax1.legend(loc="lower right", fontsize=7.5)

    ax2 = fig.add_subplot(132, projection="polar")
    for li in (1, 3, 5):
        angs, dr = res_l["layer_polar"][li]
        rads = np.radians(np.append(angs, angs[0]))
        vals = np.append(dr, dr[0]) * 1000.0
        ax2.plot(rads, vals + 20.0, lw=1.6, label=f"L{li} ({res_l['layer_roundness_um'][li-1]*1000:.1f} nm)")
    ax2.set_title("COMSOL Ø12 False Roundness\n(nm, +20nm offset)", pad=12, fontsize=10)
    ax2.legend(loc="lower right", fontsize=7.5)

    ax3 = fig.add_subplot(133)
    labels = ["Ø7 Dia\n(6um)", "Ø12 Dia\n(9um)", "Spacing\n(30um)", "Ø7 Rnd\n(1.5um)", "Ø12 Rnd\n(1.5um)", "Ø7 Cyl\n(2.5um)", "Ø12 Cyl\n(2.5um)", "Perp B\n(50um)"]
    errs = [
        res_s["max_abs_dia_err_um"], res_l["max_abs_dia_err_um"], abs(spacing_err_um),
        res_s["max_roundness_um"], res_l["max_roundness_um"],
        res_s["cylindricity_um"], res_l["cylindricity_um"], perp_b_um
    ]
    tols = [6.0, 9.0, 30.0, 1.5, 1.5, 2.5, 2.5, 50.0]
    pcts = [100.0 * e / t for e, t in zip(errs, tols)]
    bars = ax3.bar(labels, pcts, color="#1b6ca8")
    ax3.axhline(10.0, color="r", linestyle="--", lw=1.2, label="10% Limit")
    for b, e, p in zip(bars, errs, pcts):
        ax3.text(b.get_x() + b.get_width() / 2, p + 0.15, f"{e:.3f}um\n({p:.2f}%)", ha="center", va="bottom", fontsize=7)
    ax3.set_ylabel("COMSOL Virtual-CMM Error (% of Tol)")
    ax3.set_title("COMSOL 6.3 3D FEM Virtual-CMM Error Budget", fontsize=10)
    ax3.set_ylim(0, max(11.5, max(pcts) + 2.0))
    ax3.legend(fontsize=8)
    plt.tight_layout()
    plt.savefig(PNG_OUT, dpi=160)
    print(f"\nSaved COMSOL Virtual-CMM plot: {PNG_OUT}")
    print(f"Saved clean 133-row CSV      : {CSV_OUT}")


if __name__ == "__main__":
    main()
