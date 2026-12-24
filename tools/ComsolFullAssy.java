import com.comsol.model.*;
import com.comsol.model.util.*;
import java.io.*;
import java.util.*;

/**
 * Full 7-Body 3D Assembly FEM Simulation in COMSOL Multiphysics 6.3:
 *   - P01_Base_Frame (PLA+, E=3.0 GPa)
 *   - M03_Key_10x8x20 (45# Steel, E=205 GPa)
 *   - P02_Fixed_Locator (PLA+, E=3.0 GPa)
 *   - P04_Slider (PLA+, E=3.0 GPa)
 *   - P06_X_Stop & P07_Left_X_Stop (PLA+, E=3.0 GPa)
 *   - REF_ConRod_Dummy (Powder-Metallurgy Steel, E=140 GPa)
 *
 * Exports:
 *   - cad/review/CMM_Fixture_V41_FullAssy_COMSOL.mph
 *   - cad/review/comsol_full_assy_disp.png (3D full-assembly displacement contour in um)
 *   - cad/review/comsol_full_assy_stress.png (3D full-assembly von Mises stress contour in kPa)
 */
public class ComsolFullAssy {

  public static void main(String[] args) {
    try {
      String outDir = "d:\\测控课程设计\\cmm-connecting-rod-fixture_scu\\cad\\review";
      if (args != null && args.length > 0) {
        outDir = args[0];
      }
      runFullAssy(outDir);
    } catch (Exception e) {
      e.printStackTrace();
      throw new RuntimeException(e);
    }
  }

  public static void runFullAssy(String outDir) throws Exception {
    Model model = ModelUtil.create("Model");
    model.modelPath(outDir);
    model.label("CMM_Fixture_V41_FullAssy_COMSOL.mph");

    model.component().create("comp1", true);
    model.component("comp1").geom().create("geom1", 3);
    model.component("comp1").geom("geom1").lengthUnit("mm");
    GeomSequence g = model.component("comp1").geom("geom1");

    // ===== 1. P01 Base Frame (110 x 90 x 8 with dual bore window & key slot) =====
    g.create("p01_blk", "Block");
    g.feature("p01_blk").set("pos", new double[]{0, 0, 0});
    g.feature("p01_blk").set("size", new double[]{110, 90, 8});

    g.create("cut_win_s", "Cylinder");
    g.feature("cut_win_s").set("pos", new double[]{39, 42.5, -1});
    g.feature("cut_win_s").set("r", 9.0);
    g.feature("cut_win_s").set("h", 10.0);

    g.create("cut_win_l", "Cylinder");
    g.feature("cut_win_l").set("pos", new double[]{71, 42.5, -1});
    g.feature("cut_win_l").set("r", 12.0);
    g.feature("cut_win_l").set("h", 10.0);

    g.create("cut_bridge", "Block");
    g.feature("cut_bridge").set("pos", new double[]{39, 36.5, -1});
    g.feature("cut_bridge").set("size", new double[]{32, 12.0, 10.0});

    g.create("cut_key", "Block");
    g.feature("cut_key").set("pos", new double[]{50.5, 32.5, -1});
    g.feature("cut_key").set("size", new double[]{10.0, 20.0, 10.0});

    // 4x M8 mounting holes
    double[][] m8 = {{17.5, 17.5}, {92.5, 17.5}, {17.5, 67.5}, {92.5, 67.5}};
    String[] p01Cuts = new String[8];
    p01Cuts[0] = "cut_win_s"; p01Cuts[1] = "cut_win_l"; p01Cuts[2] = "cut_bridge"; p01Cuts[3] = "cut_key";
    for (int i = 0; i < 4; i++) {
      String tag = "cut_m8_" + i;
      g.create(tag, "Cylinder");
      g.feature(tag).set("pos", new double[]{m8[i][0], m8[i][1], -1});
      g.feature(tag).set("r", 4.75);
      g.feature(tag).set("h", 10.0);
      p01Cuts[4 + i] = tag;
    }

    g.create("p01", "Difference");
    g.feature("p01").selection("input").set("p01_blk");
    g.feature("p01").selection("input2").set(p01Cuts);
    g.feature("p01").set("selresult", true);

    // ===== 2. M03 Steel Key (10 x 8 x 20, X=50.5..60.5, Y=32.5..52.5, Z=0..8) =====
    g.create("m03", "Block");
    g.feature("m03").set("pos", new double[]{50.5, 32.5, 0});
    g.feature("m03").set("size", new double[]{10.0, 20.0, 8.0});
    g.feature("m03").set("selresult", true);

    // ===== 3. P02 Fixed Locator (13 mm finger span X=47.5/60.5, Z=8..11.5) =====
    g.create("p02_bar", "Block");
    g.feature("p02_bar").set("pos", new double[]{42.0, 19.0, 8.0});
    g.feature("p02_bar").set("size", new double[]{27.0, 11.0, 3.5});
    g.create("p02_mid", "Block");
    g.feature("p02_mid").set("pos", new double[]{46.0, 30.0, 8.0});
    g.feature("p02_mid").set("size", new double[]{16.0, 5.5, 3.5});
    g.create("p02_f1", "Block");
    g.feature("p02_f1").set("pos", new double[]{46.0, 35.5, 8.5});
    g.feature("p02_f1").set("size", new double[]{3.0, 4.5, 3.0});
    g.create("p02_f2", "Block");
    g.feature("p02_f2").set("pos", new double[]{59.0, 35.5, 8.5});
    g.feature("p02_f2").set("size", new double[]{3.0, 4.5, 3.0});
    g.create("p02", "Union");
    g.feature("p02").selection("input").set("p02_bar", "p02_mid", "p02_f1", "p02_f2");
    g.feature("p02").set("intbnd", false);
    g.feature("p02").set("selresult", true);

    // ===== 4. P04 Movable Slider (Y=45..61) =====
    g.create("p04_body", "Block");
    g.feature("p04_body").set("pos", new double[]{51.0, 55.0, 8.0});
    g.feature("p04_body").set("size", new double[]{9.0, 6.0, 6.0});
    g.create("p04_nose", "Block");
    g.feature("p04_nose").set("pos", new double[]{53.75, 45.0, 8.5});
    g.feature("p04_nose").set("size", new double[]{3.5, 10.0, 3.0});
    g.create("p04", "Union");
    g.feature("p04").selection("input").set("p04_body", "p04_nose");
    g.feature("p04").set("intbnd", false);
    g.feature("p04").set("selresult", true);

    // ===== 5. P06 Right X-Stop & P07 Left X-Stop (Z=8..11.5) =====
    g.create("p06", "Block");
    g.feature("p06").set("pos", new double[]{79.0, 37.5, 8.0});
    g.feature("p06").set("size", new double[]{22.0, 10.0, 3.5});
    g.feature("p06").set("selresult", true);

    g.create("p07", "Block");
    g.feature("p07").set("pos", new double[]{9.0, 37.5, 8.0});
    g.feature("p07").set("size", new double[]{24.75, 10.0, 3.5});
    g.feature("p07").set("selresult", true);

    // ===== 6. REF_ConRod_Dummy (Exact Ø7 / Ø12 / 32 mm) =====
    g.create("cr_s", "Cylinder");
    g.feature("cr_s").set("pos", new double[]{39.0, 42.5, 6.5});
    g.feature("cr_s").set("r", 5.25);
    g.feature("cr_s").set("h", 9.0);
    g.create("cr_l", "Cylinder");
    g.feature("cr_l").set("pos", new double[]{71.0, 42.5, 6.5});
    g.feature("cr_l").set("r", 8.0);
    g.feature("cr_l").set("h", 9.0);
    g.create("cr_w", "Block");
    g.feature("cr_w").set("pos", new double[]{39.0, 40.0, 8.0});
    g.feature("cr_w").set("size", new double[]{32.0, 5.0, 6.0});
    g.create("cr_u", "Union");
    g.feature("cr_u").selection("input").set("cr_s", "cr_l", "cr_w");
    g.feature("cr_u").set("intbnd", false);

    g.create("cr_bs", "Cylinder");
    g.feature("cr_bs").set("pos", new double[]{39.0, 42.5, 5.0});
    g.feature("cr_bs").set("r", 3.5);
    g.feature("cr_bs").set("h", 12.0);
    g.create("cr_bl", "Cylinder");
    g.feature("cr_bl").set("pos", new double[]{71.0, 42.5, 5.0});
    g.feature("cr_bl").set("r", 6.0);
    g.feature("cr_bl").set("h", 12.0);
    g.create("conrod", "Difference");
    g.feature("conrod").selection("input").set("cr_u");
    g.feature("conrod").selection("input2").set("cr_bs", "cr_bl");
    g.feature("conrod").set("selresult", true);

    g.run();

    // ===== Materials =====
    // Default all domains: PLA+ (3.0 GPa)
    model.component("comp1").material().create("mat_pla", "Common");
    model.component("comp1").material("mat_pla").label("PLA+ 3D Printed (3.0 GPa)");
    model.component("comp1").material("mat_pla").selection().all();
    model.component("comp1").material("mat_pla").propertyGroup("def").set("youngsmodulus", "3.0[GPa]");
    model.component("comp1").material("mat_pla").propertyGroup("def").set("poissonsratio", "0.35");
    model.component("comp1").material("mat_pla").propertyGroup("def").set("density", "1240[kg/m^3]");

    // Steel Key M03 (205 GPa)
    model.component("comp1").material().create("mat_key", "Common");
    model.component("comp1").material("mat_key").label("45# Steel Key (205 GPa)");
    model.component("comp1").material("mat_key").selection().named("geom1_m03_dom");
    model.component("comp1").material("mat_key").propertyGroup("def").set("youngsmodulus", "205[GPa]");
    model.component("comp1").material("mat_key").propertyGroup("def").set("poissonsratio", "0.29");
    model.component("comp1").material("mat_key").propertyGroup("def").set("density", "7850[kg/m^3]");

    // Connecting Rod (140 GPa)
    model.component("comp1").material().create("mat_rod", "Common");
    model.component("comp1").material("mat_rod").label("Connecting Rod Steel (140 GPa)");
    model.component("comp1").material("mat_rod").selection().named("geom1_conrod_dom");
    model.component("comp1").material("mat_rod").propertyGroup("def").set("youngsmodulus", "140[GPa]");
    model.component("comp1").material("mat_rod").propertyGroup("def").set("poissonsratio", "0.30");
    model.component("comp1").material("mat_rod").propertyGroup("def").set("density", "7200[kg/m^3]");

    // ===== Physics: Solid Mechanics =====
    model.component("comp1").physics().create("solid", "SolidMechanics", "geom1");
    model.component("comp1").physics("solid").create("grav1", "Gravity", 3);

    // Fix bottom Z=0 face (P01 base + M03 steel key resting on rigid perforated plate)
    model.component("comp1").selection().create("sel_z0", "Box");
    model.component("comp1").selection("sel_z0").set("entitydim", 2);
    model.component("comp1").selection("sel_z0").set("zmin", -0.1);
    model.component("comp1").selection("sel_z0").set("zmax", 0.1);
    model.component("comp1").selection("sel_z0").set("condition", "inside");
    model.component("comp1").physics("solid").create("fix1", "Fixed", 2);
    model.component("comp1").physics("solid").feature("fix1").selection().named("sel_z0");

    // 2.0 N clamping force on P04 slider rear face (Y=61, X=51..60, Z=8..14)
    model.component("comp1").selection().create("sel_p04_rear", "Box");
    model.component("comp1").selection("sel_p04_rear").set("entitydim", 2);
    model.component("comp1").selection("sel_p04_rear").set("xmin", 50.5);
    model.component("comp1").selection("sel_p04_rear").set("xmax", 60.5);
    model.component("comp1").selection("sel_p04_rear").set("ymin", 60.8);
    model.component("comp1").selection("sel_p04_rear").set("ymax", 61.2);
    model.component("comp1").selection("sel_p04_rear").set("zmin", 7.5);
    model.component("comp1").selection("sel_p04_rear").set("zmax", 14.5);
    model.component("comp1").selection("sel_p04_rear").set("condition", "inside");
    model.component("comp1").physics("solid").create("bndl_clamp", "BoundaryLoad", 2);
    model.component("comp1").physics("solid").feature("bndl_clamp").selection().named("sel_p04_rear");
    model.component("comp1").physics("solid").feature("bndl_clamp").set("LoadType", "TotalForce");
    model.component("comp1").physics("solid").feature("bndl_clamp").set("Ftot", new String[]{"0", "-2.0[N]", "0"});

    // Worst-case 0.20 N CMM probing force on Small Bore top layer (39, 46, 14.6) in +Y
    model.component("comp1").variable().create("var1");
    model.component("comp1").variable("var1").set(
        "w_probe", "exp(-((x-39[mm])^2+(y-46[mm])^2+(z-14.6[mm])^2)/0.36[mm^2])/(pi*0.36[mm^2])");
    model.component("comp1").physics("solid").create("bndl_probe", "BoundaryLoad", 2);
    model.component("comp1").physics("solid").feature("bndl_probe").selection().all();
    model.component("comp1").physics("solid").feature("bndl_probe").set("FperArea", new String[]{
        "0", "0.20[N]*w_probe", "0"
    });

    // Mesh
    model.component("comp1").mesh().create("mesh1");
    model.component("comp1").mesh("mesh1").create("ftet1", "FreeTet");
    model.component("comp1").mesh("mesh1").feature("size").set("hauto", 5); // Normal/Fine
    model.component("comp1").mesh("mesh1").run();

    // Study
    model.study().create("std1");
    model.study("std1").create("stat", "Stationary");
    System.out.println("Solving Full 7-Body Assembly in COMSOL 6.3...");
    model.study("std1").run();

    // Evaluate max displacement (um) and max von Mises stress (MPa) in Rod & PLA
    model.result().numerical().create("max_disp_rod", "MaxVolume");
    model.result().numerical("max_disp_rod").selection().named("geom1_conrod_dom");
    model.result().numerical("max_disp_rod").set("expr", new String[]{"solid.disp"});
    model.result().numerical("max_disp_rod").set("unit", new String[]{"um"});
    double dispRod = model.result().numerical("max_disp_rod").getReal()[0][0];

    model.result().numerical().create("max_disp_all", "MaxVolume");
    model.result().numerical("max_disp_all").selection().all();
    model.result().numerical("max_disp_all").set("expr", new String[]{"solid.disp"});
    model.result().numerical("max_disp_all").set("unit", new String[]{"um"});
    double dispAll = model.result().numerical("max_disp_all").getReal()[0][0];

    model.result().numerical().create("max_mises_all", "MaxVolume");
    model.result().numerical("max_mises_all").selection().all();
    model.result().numerical("max_mises_all").set("expr", new String[]{"solid.mises"});
    model.result().numerical("max_mises_all").set("unit", new String[]{"MPa"});
    double misesAll = model.result().numerical("max_mises_all").getReal()[0][0];

    System.out.printf(Locale.US, "FULL_ASSY_RES: MaxRodDisp=%.4f um, MaxAssyDisp=%.4f um, MaxMises=%.4f MPa%n",
        dispRod, dispAll, misesAll);

    // Plot 1: Full Assembly Displacement (um)
    model.result().create("pg1", "PlotGroup3D");
    model.result("pg1").label("Full Assembly Displacement (um)");
    model.result("pg1").create("surf1", "Surface");
    model.result("pg1").feature("surf1").set("expr", "solid.disp");
    model.result("pg1").feature("surf1").set("unit", "um");
    model.result("pg1").run();
    model.result().export().create("img1", "Image3D");
    model.result().export("img1").set("plotgroup", "pg1");
    model.result().export("img1").set("pngfilename", new File(outDir, "comsol_full_assy_disp.png").getAbsolutePath());
    model.result().export("img1").set("width", 1400);
    model.result().export("img1").set("height", 1000);
    model.result().export("img1").run();

    // Plot 2: Full Assembly von Mises Stress (kPa)
    model.result().create("pg2", "PlotGroup3D");
    model.result("pg2").label("Full Assembly von Mises Stress (kPa)");
    model.result("pg2").create("surf1", "Surface");
    model.result("pg2").feature("surf1").set("expr", "solid.mises");
    model.result("pg2").feature("surf1").set("unit", "kPa");
    model.result("pg2").run();
    model.result().export().create("img2", "Image3D");
    model.result().export("img2").set("plotgroup", "pg2");
    model.result().export("img2").set("pngfilename", new File(outDir, "comsol_full_assy_stress.png").getAbsolutePath());
    model.result().export("img2").set("width", 1400);
    model.result().export("img2").set("height", 1000);
    model.result().export("img2").run();
  }
}
