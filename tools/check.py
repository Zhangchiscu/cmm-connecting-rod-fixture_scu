"""V4.1 geometric, static equilibrium, spring physics & clearance checks. All lengths in mm."""
from pathlib import Path
import csv
import math
import sys

root = Path(__file__).resolve().parents[1]
with (root / 'data/parameters.csv').open(encoding='utf-8-sig') as f:
    d = {r['name']: float(r['value']) for r in csv.DictReader(f) if r['value']}


def compute_rod_cg_x(p, large_od_override=None):
    """Estimate connecting rod center of gravity X coordinate."""
    s_x = p['RodCenterX'] - p['Spacing'] / 2
    l_x = p['RodCenterX'] + p['Spacing'] / 2
    s_od = p['SmallOD']
    l_od = large_od_override if large_od_override is not None else p['LargeOD']
    v_s = math.pi / 4 * (s_od**2 - p['SmallD']**2) * p['RingH']
    v_l = math.pi / 4 * (l_od**2 - p['LargeD']**2) * p['RingH']
    w_start = s_x + s_od / 2
    w_end = l_x - l_od / 2
    w_len = max(0.0, w_end - w_start)
    w_mid = (w_start + w_end) / 2
    v_w = w_len * p['WebW'] * p['WebH']
    return (v_s * s_x + v_w * w_mid + v_l * l_x) / (v_s + v_w + v_l)


def review_v41(p):
    s_x = p['RodCenterX'] - p['Spacing'] / 2
    l_x = p['RodCenterX'] + p['Spacing'] / 2
    ry = p['RodCenterY']

    key_x1, key_x2 = p['KeyX'] - p['KeyW'] / 2, p['KeyX'] + p['KeyW'] / 2
    key_y1, key_y2 = ry - p['KeyL'] / 2, ry + p['KeyL'] / 2

    # Grid columns at MountX1 + k*PitchX -> 17.5, 42.5, 67.5, 92.5
    grid_x_left = p['MountX1'] + p['PitchX']
    grid_x_right = p['MountX1'] + 2 * p['PitchX']
    hole_r_chamfer = p['ThreadD'] / 2 + 0.5  # include 0.5 mm chamfer

    cg_nom = compute_rod_cg_x(p)
    cg_max = compute_rod_cg_x(p, large_od_override=17.0)

    # Spring physics check (304 stainless G = 70000 MPa)
    wire_d = p['SpringWireD']
    mean_d = (p['SpringOD'] + p['SpringID']) / 2
    # Required active coils for target SpringK
    n_active = (70000.0 * wire_d**4) / (8.0 * mean_d**3 * p['SpringK'])
    est_solid = (n_active + 2.0) * wire_d

    # Y-chain check: web +Y edge = ry + WebW/2 = 45.0
    # Slider nose: 45..55, slider body: 55..61, spring: 61..77 (16mm), guide: 77..89 (12mm)
    slider_body_y1 = key_y2 + 2.5
    slider_body_y2 = slider_body_y1 + 6.0
    spring_y2 = slider_body_y2 + p['SpringClosed']
    guide_y2 = spring_y2 + p['GuideL']

    # +Y key clamp M3 screws at (key_x1 - 1.0, key_y2 + 1.0) and (key_x2 + 1.0, key_y2 + 1.0)
    clamp_r_x, clamp_y = key_x2 + 1.0, key_y2 + 1.0
    dist_clamp_to_large_win = math.hypot(clamp_r_x - l_x, clamp_y - ry) - p['WindowL'] / 2

    checks = {
        'key vs left grid hole (w/ chamfer)': key_x1 - (grid_x_left + hole_r_chamfer),
        'key vs right grid hole (w/ chamfer)': (grid_x_right - hole_r_chamfer) - key_x2,
        'key vs small ring OD': key_x1 - (s_x + p['SmallOD'] / 2),
        'key vs large ring OD (nom 16)': (l_x - p['LargeOD'] / 2) - key_x2,
        'key vs large ring OD (max 17)': (l_x - 17.0 / 2) - key_x2,
        'rod CG inside key right edge (nom)': key_x2 - cg_nom,
        'rod CG inside key right edge (max17)': key_x2 - cg_max,
        'washer edge clearance (Ø24)': min(
            p['MountX1'], p['BaseL'] - p['MountX2'], p['MountY1'], p['BaseW'] - p['MountY2']
        ) - p['WasherD'] / 2,
        'M8 bolt engagement': p['BoltL'] - p['BaseT'] - p['WasherT'],
        'M8 bolt tip clearance (<19mm)': p['PlateT'] - (p['BoltL'] - p['BaseT'] - p['WasherT']),
        'ring bottom above plate': p['KeyH'] - p['LowerStep'],
        'small ring radial window gap': (p['WindowS'] - p['SmallOD']) / 2,
        'large ring radial window gap': (p['WindowL'] - p['LargeOD']) / 2,
        'contact top below B-face': (p['KeyH'] + p['WebH']) - p['ContactZMax'],
        'spring bottom above trough floor': (p['GuideZ'] - p['SpringOD'] / 2) - p['SpringTroughZ'],
        'spring top below B-face': (p['KeyH'] + p['WebH']) - (p['GuideZ'] + p['SpringOD'] / 2),
        'radial spring vs guide clearance': (p['SpringID'] - p['GuideD']) / 2,
        'open spring length': p['SpringClosed'] - p['Travel'],
        'spring solid margin (declared)': (p['SpringClosed'] - p['Travel']) - p['SpringSolid'],
        'spring solid margin (physics est)': (p['SpringClosed'] - p['Travel']) - est_solid,
        'guide block rear margin to BaseW': p['BaseW'] - guide_y2,
        '+Y key clamp screw vs large window': dist_clamp_to_large_win,
        'Rz anti-rotation SF (pure spring, >2)': (
            p['SpringK'] * (p['SpringFree'] - p['SpringClosed']) * 5.0
        ) / (0.2 * (60.5 - s_x)) - 2.0,
    }
    meta = {
        'cg_nom': cg_nom,
        'cg_max': cg_max,
        'n_active': n_active,
        'est_solid': est_solid,
        'guide_y2': guide_y2,
        'work_force_N': p['SpringK'] * (p['SpringFree'] - p['SpringClosed']),
        'open_force_N': p['SpringK'] * (p['SpringFree'] - p['SpringClosed'] + p['Travel']),
    }
    return checks, meta


if __name__ == '__main__':
    results, meta = review_v41(d)
    print('=== V4.1 CMM Connecting Rod Fixture Check ===')
    for k, v in results.items():
        status = 'OK' if v > 0 else 'FAIL'
        print(f'[{status:4}] {k:40} {v:6.2f} mm')
    print('--- Physics & Force Summary ---')
    print(f"Rod CG X (nom / LargeOD=17)        : {meta['cg_nom']:.2f} / {meta['cg_max']:.2f} mm (Key X: {d['KeyX']-d['KeyW']/2:.1f}~{d['KeyX']+d['KeyW']/2:.1f})")
    print(f"Spring physics (d={d['SpringWireD']}, D={(d['SpringOD']+d['SpringID'])/2}): ~{meta['n_active']:.1f} active coils, est solid {meta['est_solid']:.2f} mm")
    print(f"Working / Open clamping force      : {meta['work_force_N']:.2f} N / {meta['open_force_N']:.2f} N")
    print(f"Guide block P03 rear Y             : {meta['guide_y2']:.1f} mm (BaseW={d['BaseW']:.1f} mm)")
    # Tilt-induced elliptical roundness error at 0.3 deg on LargeD=12 (R=6)
    alpha_rad = math.radians(0.3)
    tilt_err_um = 0.5 * (d['LargeD'] / 2) * (alpha_rad**2) * 1000.0
    print(f"Cosine tilt roundness err @0.3 deg : {tilt_err_um:.3f} um (target < 0.15 um)")
    failed = [k for k, v in results.items() if v <= 0]
    if failed:
        print('FAILED CHECKS:', failed)
    else:
        print('ALL V4.1 CHECKS PASSED.')
    sys.exit(int(bool(failed)))
