# V4.1 最终版 SolidWorks 2025 建模、仿真与国标出图复核报告

- **CAD 环境**：SolidWorks 2025 (`33.0.0`)，国标第一视角模板（`gb_part.prtdot` / `gb_assembly.asmdot` / `gb_a3.drwdot` / `gb_a4.drwdot`）
- **可复现脚本**：
  - 全参数化三维建模：`tools/build_sw_v41.py`
  - 23 项参数与静力学校验：`tools/check.py`
  - 732 工况 6 自由度接触稳定与弹性误差仿真：`tools/sim_metrology_v41.py`
  - 8 套国标工程图与 PDF 自动出图：`tools/make_drawings_v41.py`

## 1. 最终验证指标汇总（全部 PASS）

| 验证维度 | 核心结果 | 状态 |
|---|---|---|
| **23 项参数/力学/弹簧校验** | 质心落键右裕量 `2.72 mm`（上限 `1.22 mm`）、压簧 `d0.5×OD6×L20` 压并余量 `5.71 mm`、M8 旋入 `10 mm < 19 mm` | **PASS** |
| **连杆替身回读** | 两孔中心距 **`32.000 mm`**，实体质心 **`CG_X = 57.74 mm`**，体积 `1797.3 mm³` | **PASS** |
| **SolidWorks 实体干涉检测** | 全装配 14 种共 17 个实体实例，**`Interferences = 0`** | **PASS** |
| **装配体关闭重开引用检查** | `cad/native/CMM_Fixture_V41.SLDASM` 重开无报错 | **PASS** |
| **732 工况 6 自由度稳定性仿真** | 双 120° V 槽轻贴为刚性形封闭；即便极端脱开 `0.1 mm` 缝隙，最小安全系数仍达 **`2.19×`**（B 面 `5.08×`） | **PASS** |
| **全 7 项被测量诱发弹性误差** | 粉末冶金钢 `E=140 GPa` 下均 **`< 0.85%` 公差**（最严大孔圆度 `0.012 μm / 1.5 μm`），详见 `cad/review/sim_metrology_v41.png` | **PASS** |
| **人手装配与 3D 打印 DFM** | `P01` 底面 6 处 M3 螺母防转沉孔 + 2 条防转滑槽；`P04` 顶插 M4 螺母槽；`P06/P07` 底面 `3×1.5 mm` 防转导键；`P03` 4.5 mm 扳手净空；`P05` 9 mm 捏持间隙；7 件全免支撑 | **PASS** |

## 2. 交付文件清单

1. **原生可编辑模型（`cad/native/`）**：`CMM_Fixture_V41.SLDASM` + 14 个 `.SLDPRT`（全部不透明高对比区分色）
2. **交换与打印文件（`cad/exchange/`）**：
   - 全装配仿真 STEP：`CMM_Fixture_V41.STEP`（可直接导入 SolidWorks Simulation / ANSYS / COMSOL）
   - 7 个毫米单位免支撑打印 STL：`P01_Base_Frame.STL` ~ `P07_Left_X_Stop.STL`
3. **国标 GB 工程图与 PDF（`cad/drawings/`）**：
   - 总装图（A3）：`CMM_Fixture_V41_Assy_GB.SLDDRW` & `.PDF`
   - 7 套打印零件图（P01 为 A3，P02~P07 为 A4）：`P01_Base_Frame_GB` ~ `P07_Left_X_Stop_GB`（`.SLDDRW` + `.PDF`）
4. **审查视图与仿真图（`cad/review/`）**：`iso.png`、`top_xy.png`、`side_xz.png`、`side_yz.png`、`sim_metrology_v41.png`
