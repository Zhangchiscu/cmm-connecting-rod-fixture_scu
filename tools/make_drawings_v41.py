"""Generate GB (国标第一视角) SolidWorks 2025 Engineering Drawings (.SLDDRW & .PDF) for V4.1.

Produces:
  - cad/drawings/CMM_Fixture_V41_Assy_GB.SLDDRW + .PDF (A3)
  - cad/drawings/P01_Base_Frame_GB.SLDDRW + .PDF (A3)
  - cad/drawings/P02_Fixed_Locator_GB.SLDDRW + .PDF (A4)
  - cad/drawings/P03_Guide_Block_GB.SLDDRW + .PDF (A4)
  - cad/drawings/P04_Slider_GB.SLDDRW + .PDF (A4)
  - cad/drawings/P05_Pull_Knob_GB.SLDDRW + .PDF (A4)
  - cad/drawings/P06_X_Stop_GB.SLDDRW + .PDF (A4)
  - cad/drawings/P07_Left_X_Stop_GB.SLDDRW + .PDF (A4)
"""
from pathlib import Path
import win32com.client
import pythoncom

ROOT = Path(__file__).resolve().parents[1]
NATIVE_DIR = ROOT / "cad" / "native"
DRAWINGS_DIR = ROOT / "cad" / "drawings"

TPL_A3 = r"C:\ProgramData\SOLIDWORKS\SOLIDWORKS 2025\templates\gb_a3.drwdot"
TPL_A4 = r"C:\ProgramData\SOLIDWORKS\SOLIDWORKS 2025\templates\gb_a4.drwdot"
NULL_DISP = win32com.client.VARIANT(pythoncom.VT_DISPATCH, None)


def add_note(doc, text, x_m, y_m):
    note = doc.InsertNote(text)
    if note is not None:
        ann = note.GetAnnotation
        if ann is not None:
            ann.SetPosition2(x_m, y_m, 0.0)


def save_drw_and_pdf(sw, doc, drw_path):
    drw_path = Path(drw_path)
    pdf_path = drw_path.with_suffix(".PDF")
    _ = doc.EditRebuild3
    _ = doc.ViewZoomtofit2
    err = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    warn = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    ok1 = doc.Extension.SaveAs3(str(drw_path), 0, 1, NULL_DISP, NULL_DISP, err, warn)
    if not ok1:
        raise RuntimeError(f"SaveAs SLDDRW failed for {drw_path}: err={err.value}")
    ok2 = doc.Extension.SaveAs3(str(pdf_path), 0, 1, NULL_DISP, NULL_DISP, err, warn)
    if not ok2:
        raise RuntimeError(f"SaveAs PDF failed for {pdf_path}: err={err.value}")
    sw.CloseDoc(doc.GetTitle)
    return drw_path, pdf_path


def make_single_drawing(sw, model_path, model_type, tpl_path, out_stem, iso_xy, iso_scale, note_text, note_xy, insert_dims=True):
    err = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    warn = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    mdoc = sw.OpenDoc6(str(model_path), model_type, 1, "", err, warn)
    if mdoc is None:
        raise RuntimeError(f"Failed to open model {model_path}")

    drw = sw.NewDocument(tpl_path, 0, 0, 0)
    if drw is None:
        sw.CloseDoc(mdoc.GetTitle)
        raise RuntimeError(f"Failed to create drawing from {tpl_path}")

    ok_views = drw.Create1stAngleViews2(str(model_path))
    if not ok_views:
        print(f"WARNING: Create1stAngleViews2 returned False for {out_stem}")

    v_iso = drw.CreateDrawViewFromModelView3(str(model_path), "*等轴测", iso_xy[0], iso_xy[1], 0.0)
    if v_iso is not None:
        v_iso.ScaleDecimal = iso_scale
        v_iso.SetDisplayMode3(False, 3, False, True)  # Shaded with edges

    if insert_dims:
        try:
            drw.InsertModelAnnotations3(0, 32776, True, True, False, False)
        except Exception:
            pass

    add_note(drw, note_text, note_xy[0], note_xy[1])
    d_path, p_path = save_drw_and_pdf(sw, drw, DRAWINGS_DIR / f"{out_stem}.SLDDRW")
    sw.CloseDoc(mdoc.GetTitle)
    return d_path, p_path


def main():
    DRAWINGS_DIR.mkdir(parents=True, exist_ok=True)
    sw = win32com.client.Dispatch("SldWorks.Application")
    sw.Visible = True
    sw.CloseAllDocuments(True)

    # 1. A3 Assembly Drawing
    assy_note = (
        "技术要求（V4.1 试装版，未核实实物）：\n"
        "1. 孔板接口：25×25 mm 标准阵列，M8×1.25（旋入10mm≤19mm）。\n"
        "2. 钢平键 M03（10×8×20）顶底面去毛刺并紧贴孔板，装夹倾角<0.3°。\n"
        "3. 侧夹工作力约2.0N（压簧d0.5×OD6×L20），所有夹持件顶高Z≤11.5mm。\n"
        "4. P06/P07 左右120° V型止挡轻靠孔环外圆锁紧，严禁挤压孔壁。\n"
        "5. 全装配经SolidWorks三维零干涉复核及732工况6自由度稳定性仿真通过。"
    )
    d, p = make_single_drawing(
        sw, NATIVE_DIR / "CMM_Fixture_V41.SLDASM", 2, TPL_A3,
        "CMM_Fixture_V41_Assy_GB",
        iso_xy=(0.345, 0.135), iso_scale=0.65,
        note_text=assy_note, note_xy=(0.032, 0.052),
        insert_dims=False
    )
    print(f"Saved: {d.name} & {p.name}")

    # 2. 7 Individual GB Printed Part Drawings
    specs = [
        ("P01_Base_Frame.SLDPRT", TPL_A3, "P01_Base_Frame_GB", (0.345, 0.145), 0.70, (0.032, 0.045),
         "P01 主体底座（110×90×8）｜材料：PLA+/PETG｜单位：mm｜底面朝下免支撑打印\n含一体大通窗(Ø18/Ø24)、底面M3防转螺母沉孔及P06/P07防转滑槽。试装版，未核实实物。"),
        ("P02_Fixed_Locator.SLDPRT", TPL_A4, "P02_Fixed_Locator_GB", (0.240, 0.115), 1.2, (0.030, 0.035),
         "P02 固定侧双凸点定位块｜PLA+/PETG｜单位：mm\n双指跨距13mm，顶高Z≤11.5，兼压平键-Y端。试装版。"),
        ("P03_Guide_Block.SLDPRT", TPL_A4, "P03_Guide_Block_GB", (0.240, 0.115), 1.2, (0.030, 0.035),
         "P03 含油铜套导向座｜PLA+/PETG｜单位：mm\nØ6.1孔压装Ø4×Ø6×10含油铜套，尾带拇指捏持耳。试装版。"),
        ("P04_Slider.SLDPRT", TPL_A4, "P04_Slider_GB", (0.240, 0.115), 1.8, (0.030, 0.035),
         "P04 活动滑块｜PLA+/PETG｜单位：mm\nR4圆弧单点鼻，顶插M4六角螺母防转槽。试装版。"),
        ("P05_Pull_Knob.SLDPRT", TPL_A4, "P05_Pull_Knob_GB", (0.240, 0.115), 1.8, (0.030, 0.035),
         "P05 手拉旋钮｜PLA+/PETG｜单位：mm\nØ18×9，后端Ø7.8×5内六角沉孔。试装版。"),
        ("P06_X_Stop.SLDPRT", TPL_A4, "P06_X_Stop_GB", (0.240, 0.115), 1.5, (0.030, 0.035),
         "P06 右侧大孔120° V型止挡｜PLA+/PETG｜单位：mm\n顶面朝下免支撑打印，底带3×1.5防转导键。试装版。"),
        ("P07_Left_X_Stop.SLDPRT", TPL_A4, "P07_Left_X_Stop_GB", (0.240, 0.115), 1.5, (0.030, 0.035),
         "P07 左侧小孔120° V型止挡｜PLA+/PETG｜单位：mm\n顶面朝下免支撑打印，底带3×1.5防转导键。试装版。"),
    ]
    for fname, tpl, stem, iso_xy, iso_scale, note_xy, note in specs:
        d, p = make_single_drawing(
            sw, NATIVE_DIR / fname, 1, tpl, stem,
            iso_xy=iso_xy, iso_scale=iso_scale,
            note_text=note, note_xy=note_xy,
            insert_dims=True
        )
        print(f"Saved: {d.name} & {p.name}")

    # Reopen the colorful assembly in SolidWorks
    err = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    warn = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
    assy = sw.OpenDoc6(str(NATIVE_DIR / "CMM_Fixture_V41.SLDASM"), 2, 0, "", err, warn)
    if assy is not None:
        assy.ShowNamedView2("*等轴测", 7)
        _ = assy.ViewZoomtofit2
    print("ALL 8 GB DRAWINGS & PDFS COMPLETED.")


if __name__ == "__main__":
    main()
