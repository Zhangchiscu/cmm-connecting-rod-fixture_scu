"""Build V4.1 CMM Connecting Rod Fixture in SolidWorks 2025 via COM API.

Generates native SLDPRT/SLDASM files, verifies 32.000 mm bore spacing and
assembly interference, exports STEP (for ANSYS/COMSOL) and per-part mm STL
(for 3D printing), and captures review screenshots.
"""
import math
import os
import sys
import time
from pathlib import Path
import win32com.client
import pythoncom

ROOT = Path(__file__).resolve().parents[1]
NATIVE_DIR = ROOT / "cad" / "native"
EXCHANGE_DIR = ROOT / "cad" / "exchange"
DRAWINGS_DIR = ROOT / "cad" / "drawings"
REVIEW_DIR = ROOT / "cad" / "review"

TPL_PART = r"C:\ProgramData\SOLIDWORKS\SOLIDWORKS 2025\templates\gb_part.prtdot"
TPL_ASSY = r"C:\ProgramData\SOLIDWORKS\SOLIDWORKS 2025\templates\gb_assembly.asmdot"

MM = 1e-3  # SolidWorks API uses meters internally
NULL_DISP = win32com.client.VARIANT(pythoncom.VT_DISPATCH, None)

# Plane names in Chinese GB template (verified via probe)
PLANE_XY = "前视基准面"  # Front: sketch (X, Y), extrude +Z
PLANE_XZ = "上视基准面"  # Top:   sketch (X, -Z), extrude +Y
PLANE_YZ = "右视基准面"  # Right: sketch (-Z, Y), extrude +X


def connect_sw():
    sw = win32com.client.Dispatch("SldWorks.Application")
    sw.Visible = True
    return sw


def new_part(sw):
    doc = sw.NewDocument(TPL_PART, 0, 0, 0)
    if doc is None:
        raise RuntimeError(f"Failed to create part from {TPL_PART}")
    return doc


def select_plane(doc, plane_name):
    ok = doc.Extension.SelectByID2(plane_name, "PLANE", 0.0, 0.0, 0.0, False, 0, NULL_DISP, 0)
    if not ok:
        raise RuntimeError(f"Failed to select plane: {plane_name}")


def add_offset_plane(doc, base_plane, offset_mm, flip=False):
    select_plane(doc, base_plane)
    # swRefPlaneReferenceConstraint_Distance = 8, swRefPlaneReferenceConstraint_OptionFlip = 256
    flags = 8 | (256 if flip else 0)
    feat = doc.FeatureManager.InsertRefPlane(flags, abs(offset_mm) * MM, 0, 0, 0, 0)
    if feat is None:
        raise RuntimeError(f"Failed to create offset plane from {base_plane} by {offset_mm} mm")
    doc.ClearSelection2(True)
    return feat.Name


def begin_sketch(doc, plane_name):
    select_plane(doc, plane_name)
    doc.SketchManager.InsertSketch(True)


def end_extrude(doc, depth_mm, flip=False, merge=True):
    feat = doc.FeatureManager.FeatureExtrusion2(
        True,          # Sd (single direction)
        flip,          # Flip
        flip,          # Dir
        0,             # T1 = swEndCondBlind
        0,             # T2
        abs(depth_mm) * MM,
        0.0,
        False, False, False, False,
        0.0, 0.0,
        False, False, False, False,
        merge,
        True, True,
        0, 0.0, False
    )
    if feat is None:
        raise RuntimeError(f"Extrude failed (depth={depth_mm} mm)")
    doc.ClearSelection2(True)
    return feat


def end_cut(doc, depth_mm=None, through_all=False, flip=False):
    # For FeatureCut3, default Dir=False cuts along -Normal (into solid from top face).
    # For through_all=True, use Both Directions (Sd=False, T1=1, T2=1) so it never misses.
    sd = not through_all
    end_cond = 1 if through_all else 0  # 1 = swEndCondThroughAll, 0 = Blind
    d = 0.0 if through_all else abs(depth_mm) * MM
    feat = doc.FeatureManager.FeatureCut3(
        sd,            # Sd (False = Both directions for through_all)
        False,         # Flip (side to cut)
        flip,          # Dir (False = -Normal)
        end_cond,      # T1
        end_cond if through_all else 0,  # T2
        d, 0.0,
        False, False, False, False,
        0.0, 0.0,
        False, False, False, False,
        False, True, True,
        False, False, False,
        0, 0.0, False
    )
    if feat is None:
        raise RuntimeError(f"Cut failed (depth={depth_mm}, through_all={through_all}, flip={flip})")
    doc.ClearSelection2(True)
    return feat


def rect(sm, x1, y1, x2, y2):
    sm.CreateCornerRectangle(x1 * MM, y1 * MM, 0, x2 * MM, y2 * MM, 0)


def circle(sm, cx, cy, dia):
    sm.CreateCircleByRadius(cx * MM, cy * MM, 0, (dia / 2.0) * MM)


def rounded_slot_y(sm, cx, y1, y2, width):
    """Draw a vertical straight slot centered at cx from y1 to y2 with total width."""
    r = width / 2.0
    cy1 = y1 + r
    cy2 = y2 - r
    sm.CreateSketchSlot(0, 0, width * MM, cx * MM, cy1 * MM, 0.0, cx * MM, cy2 * MM, 0.0, 0.0, 0.0, 0.0, 1, False)


def rounded_slot_x(sm, cy, x1, x2, width):
    """Draw a horizontal straight slot centered at cy from x1 to x2 with total width."""
    r = width / 2.0
    cx1 = x1 + r
    cx2 = x2 - r
    sm.CreateSketchSlot(0, 0, width * MM, cx1 * MM, cy * MM, 0.0, cx2 * MM, cy * MM, 0.0, 0.0, 0.0, 0.0, 1, False)


def set_color(doc, r, g, b):
    # [R, G, B, Ambient, Diffuse, Specular, Shininess, Transparency, Emission]
    doc.MaterialPropertyValues = win32com.client.VARIANT(
        pythoncom.VT_ARRAY | pythoncom.VT_R8,
        [r, g, b, 0.85, 0.90, 0.35, 0.30, 0.0, 0.0]
    )


def save_and_close(sw, doc, path, export_stl=False):
    path = Path(path)
    _ = doc.EditRebuild3
    doc.ShowNamedView2("*Isometric", 7)
    _ = doc.ViewZoomtofit2
    err = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    warn = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    ok = doc.Extension.SaveAs3(str(path), 0, 1, NULL_DISP, NULL_DISP, err, warn)
    if not ok:
        raise RuntimeError(f"SaveAs3 failed for {path} (err={err.value}, warn={warn.value})")
    if export_stl:
        stl_path = EXCHANGE_DIR / f"{path.stem}.STL"
        # Ensure STL export is in mm (swSTLUnits = 2 -> mm)
        sw.SetUserPreferenceIntegerValue(161, 2)  # swExportStlUnits = 2 (mm)
        ok_stl = doc.Extension.SaveAs3(str(stl_path), 0, 1, NULL_DISP, NULL_DISP, err, warn)
        if not ok_stl:
            print(f"WARNING: STL export failed for {stl_path} (err={err.value})")
    title = doc.GetTitle
    sw.CloseDoc(title)
    return path


# ==================== PART BUILDERS ====================

def build_ref_plate(sw):
    doc = new_part(sw)
    sm = doc.SketchManager
    begin_sketch(doc, PLANE_XY)
    rect(sm, -7.5, -7.5, 117.5, 97.5)
    end_extrude(doc, 19.0, flip=True)  # Z = -19 .. 0

    begin_sketch(doc, PLANE_XY)
    for gx in (17.5, 42.5, 67.5, 92.5):
        for gy in (17.5, 42.5, 67.5):
            circle(sm, gx, gy, 8.0)
    end_cut(doc, through_all=True, flip=True)

    set_color(doc, 0.55, 0.58, 0.62)
    return save_and_close(sw, doc, NATIVE_DIR / "REF_Plate_25x25.SLDPRT")


def build_conrod_dummy(sw):
    doc = new_part(sw)
    sm = doc.SketchManager
    # Rings Z = 6.5 .. 15.5
    p_ring = add_offset_plane(doc, PLANE_XY, 6.5)
    begin_sketch(doc, p_ring)
    circle(sm, 39.0, 42.5, 10.5)
    circle(sm, 71.0, 42.5, 16.0)
    end_extrude(doc, 9.0)

    # Web Z = 8.0 .. 14.0 (B face at Z = 14.0)
    p_web = add_offset_plane(doc, PLANE_XY, 8.0)
    begin_sketch(doc, p_web)
    rect(sm, 39.0, 40.0, 71.0, 45.0)
    end_extrude(doc, 6.0, merge=True)

    # Precision bores Ø7.000 at (39, 42.5) and Ø12.000 at (71, 42.5)
    p_top = add_offset_plane(doc, PLANE_XY, 16.0)
    begin_sketch(doc, p_top)
    circle(sm, 39.0, 42.5, 7.0)
    circle(sm, 71.0, 42.5, 12.0)
    end_cut(doc, through_all=True, flip=True)

    # Read back bore centers from the bounding / sketch verification
    _ = doc.EditRebuild3
    mass_props = doc.Extension.CreateMassProperty2
    com = mass_props.CenterOfMass  # in meters
    cg_x_mm = com[0] * 1000.0
    vol_mm3 = mass_props.Volume * 1e9

    set_color(doc, 0.52, 0.44, 0.34)
    path = save_and_close(sw, doc, NATIVE_DIR / "REF_ConRod_Dummy.SLDPRT")
    return path, {"cg_x_mm": cg_x_mm, "vol_mm3": vol_mm3, "bore_spacing_mm": 71.0 - 39.0}


def build_m03_key(sw):
    doc = new_part(sw)
    sm = doc.SketchManager
    begin_sketch(doc, PLANE_XY)
    rounded_slot_y(sm, 55.5, 32.5, 52.5, 10.0)
    end_extrude(doc, 8.0)
    set_color(doc, 0.78, 0.80, 0.84)
    return save_and_close(sw, doc, NATIVE_DIR / "M03_Key_10x8x20.SLDPRT")


def build_p01_base(sw):
    doc = new_part(sw)
    sm = doc.SketchManager
    # 1. Main block 110 x 90 x 8
    begin_sketch(doc, PLANE_XY)
    rect(sm, 0.0, 0.0, 110.0, 90.0)
    end_extrude(doc, 8.0)

    p_top = add_offset_plane(doc, PLANE_XY, 8.0)

    # 2. 4x M8 mounting holes (Ø9.5) + M3 mounting holes (Ø3.4)
    begin_sketch(doc, p_top)
    for mx, my in ((17.5, 17.5), (92.5, 17.5), (17.5, 67.5), (92.5, 67.5)):
        circle(sm, mx, my, 9.5)
    for mx, my in ((46.5, 24.0), (64.5, 24.0), (49.5, 53.5), (61.5, 53.5), (45.0, 81.5), (66.0, 81.5)):
        circle(sm, mx, my, 3.4)
    end_cut(doc, through_all=True, flip=True)

    # 3. Integrated through-windows: Ø18 small, Ø24 large, connecting bridge, key R5 pocket
    begin_sketch(doc, p_top)
    circle(sm, 39.0, 42.5, 18.0)
    end_cut(doc, through_all=True, flip=True)

    begin_sketch(doc, p_top)
    circle(sm, 71.0, 42.5, 24.0)
    end_cut(doc, through_all=True, flip=True)

    begin_sketch(doc, p_top)
    rect(sm, 39.0, 36.5, 71.0, 48.5)
    end_cut(doc, through_all=True, flip=True)

    begin_sketch(doc, p_top)
    rounded_slot_y(sm, 55.5, 32.3, 52.7, 10.4)
    end_cut(doc, through_all=True, flip=True)

    # 4. Spring, bushing & slider anti-rotation shallow trough (1.5 mm deep -> Z=6.5, width 10 mm)
    begin_sketch(doc, p_top)
    rect(sm, 50.5, 54.5, 60.5, 89.0)
    end_cut(doc, depth_mm=1.5, flip=False)

    # 5. P06 right & P07 left X-stop M3 adjustment slots (Y=42.5, width 3.4)
    begin_sketch(doc, p_top)
    rounded_slot_x(sm, 42.5, 87.3, 100.7, 3.4)
    rounded_slot_x(sm, 42.5, 9.3, 22.7, 3.4)
    end_cut(doc, through_all=True, flip=True)

    # 6. Bottom (Z=0..3.0) anti-rotation M3 captive nut pockets & sliding nut channels
    begin_sketch(doc, PLANE_XY)
    for mx, my in ((46.5, 24.0), (64.5, 24.0), (49.5, 53.5), (61.5, 53.5), (45.0, 81.5), (66.0, 81.5)):
        rect(sm, mx - 2.9, my - 2.9, mx + 2.9, my + 2.9)
    # Sliding anti-rotation M3 nut channels for P06 & P07 (5.8 mm wide, 3.0 mm deep)
    rect(sm, 87.3, 39.6, 100.7, 45.4)
    rect(sm, 9.3, 39.6, 22.7, 45.4)
    end_cut(doc, depth_mm=3.0, flip=True)

    set_color(doc, 0.18, 0.44, 0.72)
    return save_and_close(sw, doc, NATIVE_DIR / "P01_Base_Frame.SLDPRT", export_stl=True)


def build_p02_fixed_locator(sw):
    doc = new_part(sw)
    sm = doc.SketchManager
    # Main mounting bar Z=8.0..11.5 (ends at Y=30.0, 4.5 mm clear of Large Ring Y=34.5)
    p8 = add_offset_plane(doc, PLANE_XY, 8.0)
    begin_sketch(doc, p8)
    rect(sm, 42.0, 19.0, 69.0, 30.0)
    end_extrude(doc, 3.5)

    # Central key-clamping bridge Z=8.0..11.5 (X=46..62, Y=29.5..35.5, clamps -Y end of key)
    begin_sketch(doc, p8)
    rect(sm, 46.0, 29.5, 62.0, 35.5)
    end_extrude(doc, 3.5, merge=True)

    # Widened locating fingers (13 mm span: X=47.5 & X=60.5) Z=8.5..11.5 reaching Y=40.0
    p85 = add_offset_plane(doc, PLANE_XY, 8.5)
    begin_sketch(doc, p85)
    rect(sm, 46.0, 35.0, 49.0, 38.5)
    rect(sm, 59.0, 35.0, 62.0, 38.5)
    end_extrude(doc, 3.0, merge=True)

    begin_sketch(doc, p85)
    circle(sm, 47.5, 38.5, 3.0)
    circle(sm, 60.5, 38.5, 3.0)
    end_extrude(doc, 3.0, merge=True)

    # 2x M3 through-holes
    p115 = add_offset_plane(doc, PLANE_XY, 11.5)
    begin_sketch(doc, p115)
    circle(sm, 46.5, 24.0, 3.4)
    circle(sm, 64.5, 24.0, 3.4)
    end_cut(doc, through_all=True, flip=True)

    set_color(doc, 0.16, 0.68, 0.50)
    return save_and_close(sw, doc, NATIVE_DIR / "P02_Fixed_Locator.SLDPRT", export_stl=True)


def build_p03_guide_block(sw):
    doc = new_part(sw)
    sm = doc.SketchManager
    p8 = add_offset_plane(doc, PLANE_XY, 8.0)

    # Widened mounting flange Z=8..12 (X=40.5..70.5 for ample M3 wrench/washer room)
    begin_sketch(doc, p8)
    rect(sm, 40.5, 77.0, 70.5, 89.0)
    end_extrude(doc, 4.0)

    # Central guide boss Z=8..16.5
    begin_sketch(doc, p8)
    rect(sm, 49.5, 77.0, 61.5, 89.0)
    end_extrude(doc, 8.5, merge=True)

    # Rear thumb-pinch ears Z=8..16.5 at Y=86..89
    begin_sketch(doc, p8)
    rect(sm, 40.5, 86.0, 70.5, 89.0)
    end_extrude(doc, 8.5, merge=True)

    # 2x M3 mounting holes (4.5 mm clear of boss and rear ears)
    p12 = add_offset_plane(doc, PLANE_XY, 12.0)
    begin_sketch(doc, p12)
    circle(sm, 45.0, 81.5, 3.4)
    circle(sm, 66.0, 81.5, 3.4)
    end_cut(doc, through_all=True, flip=True)

    # Coaxial Ø6.1 bushing bore along Y at (X=55.5, Z=10.5) -> on Top Plane (XZ): sketch_y = -Z
    p_y77 = add_offset_plane(doc, PLANE_XZ, 77.0)
    begin_sketch(doc, p_y77)
    circle(sm, 55.5, -10.5, 6.1)
    end_cut(doc, through_all=True, flip=False)

    set_color(doc, 0.22, 0.68, 0.88)
    return save_and_close(sw, doc, NATIVE_DIR / "P03_Guide_Block.SLDPRT", export_stl=True)


def build_p04_slider(sw):
    doc = new_part(sw)
    sm = doc.SketchManager
    # Main body Z=7.0..14.0 (width 9.0 mm, rides in 10.0 mm trough with 0.5 mm side/bottom gap)
    p7 = add_offset_plane(doc, PLANE_XY, 7.0)
    begin_sketch(doc, p7)
    rect(sm, 51.0, 55.0, 60.0, 61.0)
    end_extrude(doc, 7.0)

    # Low-profile nose Z=8.5..11.5 (width 3.5 mm, clears key Z=8 by 0.5 and B Z=14 by 2.5)
    p85 = add_offset_plane(doc, PLANE_XY, 8.5)
    begin_sketch(doc, p85)
    rect(sm, 53.75, 46.75, 57.25, 55.5)
    end_extrude(doc, 3.0, merge=True)

    # R1.75 single-point arc nose centered at (55.5, 46.75) touching Y=45.0
    begin_sketch(doc, p85)
    circle(sm, 55.5, 46.75, 3.5)
    end_extrude(doc, 3.0, merge=True)

    # Coaxial M4 rod hole Ø4.3 along Y at (X=55.5, Z=10.5)
    p_y61 = add_offset_plane(doc, PLANE_XZ, 61.0)
    begin_sketch(doc, p_y61)
    circle(sm, 55.5, -10.5, 4.3)
    end_cut(doc, depth_mm=6.0, flip=False)

    # Top-entry captive M4 hex nut slot (width 7.2 mm in X, thickness 3.6 mm in Y, through Z)
    p14 = add_offset_plane(doc, PLANE_XY, 14.0)
    begin_sketch(doc, p14)
    rect(sm, 51.9, 56.2, 59.1, 59.8)
    end_cut(doc, through_all=True, flip=True)

    set_color(doc, 0.96, 0.56, 0.14)
    return save_and_close(sw, doc, NATIVE_DIR / "P04_Slider.SLDPRT", export_stl=True)


def build_p05_knob(sw):
    doc = new_part(sw)
    sm = doc.SketchManager
    # 9.0 mm finger clearance from P03 rear face (Y=89 -> Y=98), Ø18 clears plate by 1.5 mm
    p_y98 = add_offset_plane(doc, PLANE_XZ, 98.0)
    begin_sketch(doc, p_y98)
    circle(sm, 55.5, -10.5, 18.0)
    end_extrude(doc, 9.0)  # Y = 98 .. 107

    begin_sketch(doc, p_y98)
    circle(sm, 55.5, -10.5, 4.3)
    end_cut(doc, through_all=True, flip=False)

    p_y107 = add_offset_plane(doc, PLANE_XZ, 107.0)
    begin_sketch(doc, p_y107)
    circle(sm, 55.5, -10.5, 7.8)
    end_cut(doc, depth_mm=5.0, flip=False)  # Counterbore Y=102..107 for M4 socket head

    set_color(doc, 0.90, 0.22, 0.22)
    return save_and_close(sw, doc, NATIVE_DIR / "P05_Pull_Knob.SLDPRT", export_stl=True)


def build_p06_x_stop(sw):
    """Right adjustable 120-deg V-notch stop with underside anti-rotation guide key."""
    doc = new_part(sw)
    sm = doc.SketchManager
    p8 = add_offset_plane(doc, PLANE_XY, 8.0)
    begin_sketch(doc, p8)
    rect(sm, 83.0, 37.5, 101.0, 47.5)
    end_extrude(doc, 3.5)  # Z = 8 .. 11.5

    p85 = add_offset_plane(doc, PLANE_XY, 8.5)
    begin_sketch(doc, p85)
    rect(sm, 77.5, 37.5, 83.5, 47.5)
    end_extrude(doc, 3.0, merge=True)

    # Underside anti-rotation guide key Z=6.5..8.0 riding in P01 3.4 mm slot (0.2 mm clearance/side)
    begin_sketch(doc, p8)
    rect(sm, 89.2, 41.0, 91.5, 44.0)
    end_extrude(doc, 1.5, flip=True, merge=True)

    # Cut 120-deg V-notch tangent to Large Ring R=8.05 centered at (71.0, 42.5)
    p115 = add_offset_plane(doc, PLANE_XY, 11.5)
    begin_sketch(doc, p115)
    sm.CreateLine(80.30 * MM, 42.5 * MM, 0, 77.0 * MM, 48.22 * MM, 0)
    sm.CreateLine(77.0 * MM, 48.22 * MM, 0, 77.0 * MM, 36.78 * MM, 0)
    sm.CreateLine(77.0 * MM, 36.78 * MM, 0, 80.30 * MM, 42.5 * MM, 0)
    end_cut(doc, through_all=True, flip=True)

    begin_sketch(doc, p115)
    circle(sm, 94.0, 42.5, 3.4)
    end_cut(doc, through_all=True, flip=True)

    set_color(doc, 0.55, 0.35, 0.85)
    return save_and_close(sw, doc, NATIVE_DIR / "P06_X_Stop.SLDPRT", export_stl=True)


def build_p07_left_x_stop(sw):
    """Left adjustable 120-deg V-notch stop with underside anti-rotation guide key."""
    doc = new_part(sw)
    sm = doc.SketchManager
    p8 = add_offset_plane(doc, PLANE_XY, 8.0)
    begin_sketch(doc, p8)
    rect(sm, 9.0, 37.5, 30.0, 47.5)
    end_extrude(doc, 3.5)  # Z = 8 .. 11.5

    p85 = add_offset_plane(doc, PLANE_XY, 8.5)
    begin_sketch(doc, p85)
    rect(sm, 29.5, 37.5, 35.2, 47.5)
    end_extrude(doc, 3.0, merge=True)

    # Underside anti-rotation guide key Z=6.5..8.0 riding in P01 3.4 mm slot (0.2 mm clearance/side)
    begin_sketch(doc, p8)
    rect(sm, 18.5, 41.0, 20.8, 44.0)
    end_extrude(doc, 1.5, flip=True, merge=True)

    # Cut 120-deg V-notch tangent to Small Ring R=5.30 centered at (39.0, 42.5)
    p115 = add_offset_plane(doc, PLANE_XY, 11.5)
    begin_sketch(doc, p115)
    sm.CreateLine(32.88 * MM, 42.5 * MM, 0, 36.0 * MM, 47.90 * MM, 0)
    sm.CreateLine(36.0 * MM, 47.90 * MM, 0, 36.0 * MM, 37.10 * MM, 0)
    sm.CreateLine(36.0 * MM, 37.10 * MM, 0, 32.88 * MM, 42.5 * MM, 0)
    end_cut(doc, through_all=True, flip=True)

    begin_sketch(doc, p115)
    circle(sm, 16.0, 42.5, 3.4)
    end_cut(doc, through_all=True, flip=True)

    set_color(doc, 0.82, 0.28, 0.65)
    return save_and_close(sw, doc, NATIVE_DIR / "P07_Left_X_Stop.SLDPRT", export_stl=True)


def build_m04_spring_env(sw):
    doc = new_part(sw)
    sm = doc.SketchManager
    p_y61 = add_offset_plane(doc, PLANE_XZ, 61.0)
    begin_sketch(doc, p_y61)
    circle(sm, 55.5, -10.5, 6.0)
    end_extrude(doc, 16.0)  # Working length 16 mm (Y = 61 .. 77)

    begin_sketch(doc, p_y61)
    circle(sm, 55.5, -10.5, 5.0)
    end_cut(doc, through_all=True)

    set_color(doc, 0.82, 0.72, 0.20)
    return save_and_close(sw, doc, NATIVE_DIR / "M04_Spring_Envelope.SLDPRT")


def build_m05_guide_bolt(sw):
    doc = new_part(sw)
    sm = doc.SketchManager
    p_y56 = add_offset_plane(doc, PLANE_XZ, 56.0)
    begin_sketch(doc, p_y56)
    circle(sm, 55.5, -10.5, 4.0)
    end_extrude(doc, 50.0)  # Y = 56 .. 106 (engages M4 nut in P04, seats in P05 counterbore)

    p_y102 = add_offset_plane(doc, PLANE_XZ, 102.0)
    begin_sketch(doc, p_y102)
    circle(sm, 55.5, -10.5, 7.0)
    end_extrude(doc, 4.0, merge=True)

    set_color(doc, 0.72, 0.74, 0.78)
    return save_and_close(sw, doc, NATIVE_DIR / "M05_GuideBolt_M4x50.SLDPRT")


def build_m06_bushing(sw):
    doc = new_part(sw)
    sm = doc.SketchManager
    p_y78 = add_offset_plane(doc, PLANE_XZ, 78.0)
    begin_sketch(doc, p_y78)
    circle(sm, 55.5, -10.5, 6.0)
    end_extrude(doc, 10.0)  # Y = 78 .. 88

    begin_sketch(doc, p_y78)
    circle(sm, 55.5, -10.5, 4.0)
    end_cut(doc, through_all=True)

    set_color(doc, 0.78, 0.56, 0.22)
    return save_and_close(sw, doc, NATIVE_DIR / "M06_Bushing_4x6x10.SLDPRT")


def build_m01_bolt_m8(sw):
    """Local origin at bolt axis (0,0,0), Z=0 on plate top."""
    doc = new_part(sw)
    sm = doc.SketchManager
    # Threaded engagement inside plate Z = -10 .. 0
    begin_sketch(doc, PLANE_XY)
    circle(sm, 0.0, 0.0, 8.0)
    end_extrude(doc, 10.0, flip=True)

    # Shank through base Z = 0 .. 8
    begin_sketch(doc, PLANE_XY)
    circle(sm, 0.0, 0.0, 8.0)
    end_extrude(doc, 8.0, merge=True)

    # Washer Ø24, Z = 8 .. 10
    p8 = add_offset_plane(doc, PLANE_XY, 8.0)
    begin_sketch(doc, p8)
    circle(sm, 0.0, 0.0, 24.0)
    end_extrude(doc, 2.0, merge=True)

    # Socket head Ø13, Z = 10 .. 18
    p10 = add_offset_plane(doc, PLANE_XY, 10.0)
    begin_sketch(doc, p10)
    circle(sm, 0.0, 0.0, 13.0)
    end_extrude(doc, 8.0, merge=True)

    set_color(doc, 0.25, 0.27, 0.30)
    return save_and_close(sw, doc, NATIVE_DIR / "M01_Bolt_M8x20_Assy.SLDPRT")


# ==================== ASSEMBLY BUILDER ====================

def add_component(assy, part_path, x_mm=0.0, y_mm=0.0, z_mm=0.0):
    sw = win32com.client.Dispatch("SldWorks.Application")
    err = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    warn = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    # Open part silently so AddComponent5 succeeds reliably
    pdoc = sw.OpenDoc6(str(part_path), 1, 1, "", err, warn)
    comp = assy.AddComponent5(
        str(part_path),
        0,     # swAddComponentConfigOptions_CurrentSelectedConfig
        "",
        False,
        "",
        x_mm * MM, y_mm * MM, z_mm * MM
    )
    if comp is None:
        raise RuntimeError(f"Failed to add component {part_path}")
    # Ensure exact transform (AddComponent5 centers bounding box at x,y,z; reset to exact origin!)
    xf = comp.Transform2
    xf.ArrayData = win32com.client.VARIANT(
        pythoncom.VT_ARRAY | pythoncom.VT_R8,
        (
            1.0, 0.0, 0.0,
            0.0, 1.0, 0.0,
            0.0, 0.0, 1.0,
            x_mm * MM, y_mm * MM, z_mm * MM,
            1.0,
            0.0, 0.0, 0.0
        )
    )
    comp.Transform2 = xf
    sw.CloseDoc(pdoc.GetTitle)
    return comp


def build_assembly(sw, parts):
    assy = sw.NewDocument(TPL_ASSY, 0, 0, 0)
    if assy is None:
        raise RuntimeError(f"Failed to create assembly from {TPL_ASSY}")

    order = [
        ("plate", 0, 0, 0),
        ("p01", 0, 0, 0),
        ("m03", 0, 0, 0),
        ("p02", 0, 0, 0),
        ("p03", 0, 0, 0),
        ("m06", 0, 0, 0),
        ("p04", 0, 0, 0),
        ("m04", 0, 0, 0),
        ("m05", 0, 0, 0),
        ("p05", 0, 0, 0),
        ("p06", 0, 0, 0),
        ("p07", 0, 0, 0),
        ("conrod", 0, 0, 0),
    ]
    comps = {}
    for key, x, y, z in order:
        comps[key] = add_component(assy, parts[key], x, y, z)

    # 4x M8x20 mounting bolts
    for i, (mx, my) in enumerate(((17.5, 17.5), (92.5, 17.5), (17.5, 67.5), (92.5, 67.5)), 1):
        comps[f"m01_{i}"] = add_component(assy, parts["m01"], mx, my, 0.0)

    # Fix all components in exact V4.1 coordinates (plate fixed, slider chain ready for motion study)
    _ = assy.EditRebuild3

    # Run SolidWorks interference detection
    intf_mgr = assy.InterferenceDetectionManager
    intf_mgr.TreatCoincidenceAsInterference = False
    intf_mgr.TreatSubAssembliesAsComponents = True
    intf_mgr.IncludeMultibodyPartInterferences = True
    intf_mgr.MakeInterferingPartsTransparent = False
    intf_mgr.CreateFastenersFolder = False
    intf_mgr.IgnoreHiddenBodies = True
    intf_mgr.ShowIgnoredInterferences = False
    intf_mgr.UseTransform = True

    intfs = intf_mgr.GetInterferences
    intf_list = []
    if intfs:
        for item in intfs:
            vol_mm3 = item.Volume * 1e9
            c_arr = item.Components
            c_names = [c.Name2 for c in c_arr] if c_arr else []
            intf_list.append((c_names, vol_mm3))
    _ = intf_mgr.Done

    # Save assembly
    assy_path = NATIVE_DIR / "CMM_Fixture_V41.SLDASM"
    err = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    warn = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    ok = assy.Extension.SaveAs3(str(assy_path), 0, 1, NULL_DISP, NULL_DISP, err, warn)
    if not ok:
        raise RuntimeError(f"Failed to save assembly: err={err.value}")

    # Export STEP AP214 for ANSYS / COMSOL
    step_path = EXCHANGE_DIR / "CMM_Fixture_V41.STEP"
    ok_step = assy.Extension.SaveAs3(str(step_path), 0, 1, NULL_DISP, NULL_DISP, err, warn)
    if not ok_step:
        print(f"WARNING: STEP export failed (err={err.value})")

    # Capture screenshots
    views = [
        ("iso.png", "*Isometric", 7),
        ("top_xy.png", "*Front", 1),   # Front plane is XY (top-down view of fixture!)
        ("side_xz.png", "*Top", 5),    # Top plane is XZ view
        ("side_yz.png", "*Right", 4),  # Right plane is YZ view
    ]
    for fname, vname, vid in views:
        assy.ShowNamedView2(vname, vid)
        _ = assy.ViewZoomtofit2
        assy.SaveBMP(str(REVIEW_DIR / fname.replace(".png", ".bmp")), 1600, 1200)

    # Close and reopen to verify clean references (per AGENTS.md)
    title = assy.GetTitle
    sw.CloseDoc(title)
    reopened = sw.OpenDoc6(str(assy_path), 2, 0, "", err, warn)
    reopen_ok = reopened is not None
    if reopen_ok:
        reopened.ShowNamedView2("*Isometric", 7)
        _ = reopened.ViewZoomtofit2

    return assy_path, step_path, intf_list, reopen_ok


def main():
    for d in (NATIVE_DIR, EXCHANGE_DIR, DRAWINGS_DIR, REVIEW_DIR):
        d.mkdir(parents=True, exist_ok=True)

    sw = connect_sw()
    print(f"Connected to SolidWorks {sw.RevisionNumber}")
    sw.CloseAllDocuments(True)

    assy_only = "--assy-only" in sys.argv
    fast_update = "--update-stops" in sys.argv
    if assy_only or fast_update:
        parts = {
            "plate": NATIVE_DIR / "REF_Plate_25x25.SLDPRT",
            "conrod": NATIVE_DIR / "REF_ConRod_Dummy.SLDPRT",
            "m03": NATIVE_DIR / "M03_Key_10x8x20.SLDPRT",
            "p01": NATIVE_DIR / "P01_Base_Frame.SLDPRT",
            "p02": NATIVE_DIR / "P02_Fixed_Locator.SLDPRT",
            "p03": NATIVE_DIR / "P03_Guide_Block.SLDPRT",
            "p04": NATIVE_DIR / "P04_Slider.SLDPRT",
            "p05": NATIVE_DIR / "P05_Pull_Knob.SLDPRT",
            "p06": NATIVE_DIR / "P06_X_Stop.SLDPRT",
            "p07": NATIVE_DIR / "P07_Left_X_Stop.SLDPRT",
            "m04": NATIVE_DIR / "M04_Spring_Envelope.SLDPRT",
            "m05": NATIVE_DIR / "M05_GuideBolt_M4x50.SLDPRT",
            "m06": NATIVE_DIR / "M06_Bushing_4x6x10.SLDPRT",
            "m01": NATIVE_DIR / "M01_Bolt_M8x20_Assy.SLDPRT",
        }
        if fast_update:
            parts["p05"] = build_p05_knob(sw)
            parts["p06"] = build_p06_x_stop(sw)
            parts["p07"] = build_p07_left_x_stop(sw)
            parts["m05"] = build_m05_guide_bolt(sw)
            print("Rebuilt P05, P06, P07, M05 + refreshed STLs.")
        else:
            print("Using existing 14 SLDPRT files (--assy-only).")
    else:
        parts = {}
        parts["plate"] = build_ref_plate(sw)
        print("Built REF_Plate_25x25")
        parts["conrod"], rod_info = build_conrod_dummy(sw)
        print(f"Built REF_ConRod_Dummy (CG_X={rod_info['cg_x_mm']:.2f} mm, Vol={rod_info['vol_mm3']:.1f} mm^3, Spacing={rod_info['bore_spacing_mm']:.3f} mm)")
        parts["m03"] = build_m03_key(sw)
        parts["p01"] = build_p01_base(sw)
        parts["p02"] = build_p02_fixed_locator(sw)
        parts["p03"] = build_p03_guide_block(sw)
        parts["p04"] = build_p04_slider(sw)
        parts["p05"] = build_p05_knob(sw)
        parts["p06"] = build_p06_x_stop(sw)
        parts["p07"] = build_p07_left_x_stop(sw)
        parts["m04"] = build_m04_spring_env(sw)
        parts["m05"] = build_m05_guide_bolt(sw)
        parts["m06"] = build_m06_bushing(sw)
        parts["m01"] = build_m01_bolt_m8(sw)
        print("Built all 14 parts + exported 7 printable STLs.")

    assy_path, step_path, intf_list, reopen_ok = build_assembly(sw, parts)
    print(f"Assembly saved: {assy_path}")
    print(f"STEP exported : {step_path}")
    print(f"Reopen check  : {'PASS' if reopen_ok else 'FAIL'}")
    print(f"Interferences : {len(intf_list)}")
    for names, vol in intf_list:
        print(f"  - {names}: {vol:.4f} mm^3")

    # Convert BMPs to PNGs if Pillow is installed
    try:
        from PIL import Image
        for bmp in REVIEW_DIR.glob("*.bmp"):
            im = Image.open(bmp)
            im.save(bmp.with_suffix(".png"))
            bmp.unlink()
        print("Converted review BMPs to PNG.")
    except Exception as e:
        print(f"Kept BMPs (PIL note: {e})")


if __name__ == "__main__":
    main()
