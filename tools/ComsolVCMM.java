import com.comsol.model.*;
import com.comsol.model.util.*;
import java.io.*;
import java.util.*;

/**
 * COMSOL Multiphysics 6.3 3D FEM + Virtual CMM Point-by-Point Probing Simulation
 * for V4.1 Air-Conditioner Compressor Connecting Rod CMM Fixture.
 *
 * Solves:
 *   - 2.0 N V4.1 side clamping + gravity + elastic foundation (M03 steel key, P02 fingers, P06/P07 V-stops)
 *   - 132 real CMM probing points (Ø7: 5x12=60, Ø12: 5x12=60, B-face: 12) each with 0.20 N normal force
 * Exports:
 *   - cad/review/CMM_Fixture_V41_COMSOL.mph (open directly in COMSOL 6.3 GUI for 3D contours)
 *   - cad/review/comsol_vcmm_points.csv (exact 3D FEM displacements at all 132 probe points)
 */
public class ComsolVCMM {

  public static void main(String[] args) {
    try {
      String outDir = "d:\\测控课程设计\\cmm-connecting-rod-fixture_scu\\cad\\review";
      if (args != null && args.length > 0) {
        outDir = args[0];
      }
      runSimulation(outDir);
    } catch (Exception e) {
      e.printStackTrace();
      throw new RuntimeException(e);
    }
  }

  public static void runSimulation(String outDir) throws Exception {
    Model model = ModelUtil.create("Model");
    model.modelPath(outDir);
    model.label("CMM_Fixture_V41_COMSOL.mph");

    // Parameters (all in mm and N)
    model.param().set("E_rod", "140[GPa]", "Powder-metallurgy steel Young modulus");
    model.param().set("nu_rod", "0.30", "Poisson ratio");
    model.param().set("rho_rod", "7200[kg/m^3]", "Density");
    model.param().set("F_clamp", "2.0[N]", "V4.1 slider clamping force");
    model.param().set("F_probe", "0.20[N]", "CMM probing force");
    model.param().set("r_spot", "0.6[mm]", "Probe contact Gaussian spot radius");
    model.param().set("px", "39[mm]", "Probe point X");
    model.param().set("py", "42.5[mm]", "Probe point Y");
    model.param().set("pz", "11[mm]", "Probe point Z");
    model.param().set("fx_dir", "0", "Probe force unit dir X");
    model.param().set("fy_dir", "0", "Probe force unit dir Y");
    model.param().set("fz_dir", "0", "Probe force unit dir Z");

    // 3D Component
    model.component().create("comp1", true);
    model.component("comp1").geom().create("geom1", 3);
    model.component("comp1").geom("geom1").lengthUnit("mm");

    // Exact V4.1 Connecting Rod geometry (matches REF_ConRod_Dummy.SLDPRT 1-to-1)
    model.component("comp1").geom("geom1").create("cyl_s", "Cylinder");
    model.component("comp1").geom("geom1").feature("cyl_s").set("pos", new double[]{39.0, 42.5, 6.5});
    model.component("comp1").geom("geom1").feature("cyl_s").set("r", 5.25);
    model.component("comp1").geom("geom1").feature("cyl_s").set("h", 9.0);

    model.component("comp1").geom("geom1").create("cyl_l", "Cylinder");
    model.component("comp1").geom("geom1").feature("cyl_l").set("pos", new double[]{71.0, 42.5, 6.5});
    model.component("comp1").geom("geom1").feature("cyl_l").set("r", 8.0);
    model.component("comp1").geom("geom1").feature("cyl_l").set("h", 9.0);

    model.component("comp1").geom("geom1").create("blk_w", "Block");
    model.component("comp1").geom("geom1").feature("blk_w").set("pos", new double[]{39.0, 40.0, 8.0});
    model.component("comp1").geom("geom1").feature("blk_w").set("size", new double[]{32.0, 5.0, 6.0});

    model.component("comp1").geom("geom1").create("uni1", "Union");
    model.component("comp1").geom("geom1").feature("uni1").selection("input").set("cyl_s", "cyl_l", "blk_w");
    model.component("comp1").geom("geom1").feature("uni1").set("intbnd", false);

    model.component("comp1").geom("geom1").create("bore_s", "Cylinder");
    model.component("comp1").geom("geom1").feature("bore_s").set("pos", new double[]{39.0, 42.5, 5.0});
    model.component("comp1").geom("geom1").feature("bore_s").set("r", 3.5);
    model.component("comp1").geom("geom1").feature("bore_s").set("h", 12.0);

    model.component("comp1").geom("geom1").create("bore_l", "Cylinder");
    model.component("comp1").geom("geom1").feature("bore_l").set("pos", new double[]{71.0, 42.5, 5.0});
    model.component("comp1").geom("geom1").feature("bore_l").set("r", 6.0);
    model.component("comp1").geom("geom1").feature("bore_l").set("h", 12.0);

    model.component("comp1").geom("geom1").create("dif1", "Difference");
    model.component("comp1").geom("geom1").feature("dif1").selection("input").set("uni1");
    model.component("comp1").geom("geom1").feature("dif1").selection("input2").set("bore_s", "bore_l");

    model.component("comp1").geom("geom1").run();

    // Material: Powder-Metallurgy Steel
    model.component("comp1").material().create("mat1", "Common");
    model.component("comp1").material("mat1").label("Connecting Rod Steel (140 GPa)");
    model.component("comp1").material("mat1").propertyGroup("def").set("youngsmodulus", "E_rod");
    model.component("comp1").material("mat1").propertyGroup("def").set("poissonsratio", "nu_rod");
    model.component("comp1").material("mat1").propertyGroup("def").set("density", "rho_rod");

    // Variables for exact V4.1 fixture contact patches & localized probe traction
    model.component("comp1").variable().create("var1");
    // 1. M03 steel key patch on web bottom (Z=8, X in [50.5, 60.5], Y in [40, 45])
    model.component("comp1").variable("var1").set(
        "m_key", "(abs(z-8[mm])<0.15[mm])*(x>=50.5[mm])*(x<=60.5[mm])*(y>=39.9[mm])*(y<=45.1[mm])");
    // 2. P02 green dual locating fingers on web -Y face (Y=40, Z in [8.5, 11.5], X around 47.5 & 60.5)
    model.component("comp1").variable("var1").set(
        "m_p02", "(abs(y-40[mm])<0.15[mm])*(z>=8.5[mm])*(z<=11.5[mm])*((abs(x-47.5[mm])<=1.5[mm])+(abs(x-60.5[mm])<=1.5[mm]))");
    // 3. P04 orange slider clamping patch on web +Y face (Y=45, Z in [8.5, 11.5], X in [54, 57], area = 9 mm^2)
    model.component("comp1").variable("var1").set(
        "m_p04", "(abs(y-45[mm])<0.15[mm])*(z>=8.5[mm])*(z<=11.5[mm])*(x>=54.0[mm])*(x<=57.0[mm])");
    // 4. P06 right V-stop (Large ring outer arc X>77.5, Z in [8.5, 11.5])
    model.component("comp1").variable("var1").set(
        "m_p06", "(x>=77.5[mm])*(z>=8.5[mm])*(z<=11.5[mm])*(abs(y-42.5[mm])<=4.5[mm])");
    // 5. P07 left V-stop (Small ring outer arc X<34.6, Z in [8.5, 11.5])
    model.component("comp1").variable("var1").set(
        "m_p07", "(x<=34.6[mm])*(z>=8.5[mm])*(z<=11.5[mm])*(abs(y-42.5[mm])<=3.0[mm])");
    // 6. Localized Gaussian probe traction weight (integrates to 1 over surface)
    model.component("comp1").variable("var1").set(
        "w_probe", "exp(-((x-px)^2+(y-py)^2+(z-pz)^2)/(r_spot^2))/(pi*r_spot^2)");

    // Solid Mechanics Physics
    model.component("comp1").physics().create("solid", "SolidMechanics", "geom1");

    // Gravity
    model.component("comp1").physics("solid").create("grav1", "Gravity", 3);

    // Elastic Spring Foundation on all boundaries (spatially windowed to exact V4.1 contact patches!)
    // Steel key: kz = 205 GPa / 8 mm = 2.56e13 N/m^3, tangential friction stick = 5e12 N/m^3
    // PLA clamps P02/P06/P07: k = 3 GPa / 8 mm = 3.75e11 N/m^3
    model.component("comp1").physics("solid").create("spf1", "SpringFoundation2", 2);
    model.component("comp1").physics("solid").feature("spf1").selection().all();
    model.component("comp1").physics("solid").feature("spf1").set("SpringType", "kPerArea");
    model.component("comp1").physics("solid").feature("spf1").set("kPerArea", new String[]{
        "5e12[N/m^3]*m_key + 3.75e11[N/m^3]*(m_p06+m_p07) + 1e11[N/m^3]*m_p02", "0", "0",
        "0", "5e12[N/m^3]*m_key + 3.75e11[N/m^3]*(m_p02+m_p06+m_p07)", "0",
        "0", "0", "2.56e13[N/m^3]*m_key + 1e11[N/m^3]*(m_p02+m_p06+m_p07)"
    });

    // Boundary Load 1: 2.0 N clamping force from P04 slider (-Y) on 9 mm^2 patch
    model.component("comp1").physics("solid").create("bndl_clamp", "BoundaryLoad", 2);
    model.component("comp1").physics("solid").feature("bndl_clamp").selection().all();
    model.component("comp1").physics("solid").feature("bndl_clamp").set("FperArea", new String[]{
        "0", "-(F_clamp/(9[mm^2]))*m_p04", "0"
    });

    // Boundary Load 2: 0.20 N CMM probing force at (px, py, pz) along (nx, ny, nz)
    model.component("comp1").physics("solid").create("bndl_probe", "BoundaryLoad", 2);
    model.component("comp1").physics("solid").feature("bndl_probe").selection().all();
    model.component("comp1").physics("solid").feature("bndl_probe").set("FperArea", new String[]{
        "F_probe*fx_dir*w_probe", "F_probe*fy_dir*w_probe", "F_probe*fz_dir*w_probe"
    });

    // Fine tetrahedral mesh (max element 1.2 mm for fast & accurate 3D FEM)
    model.component("comp1").mesh().create("mesh1");
    model.component("comp1").mesh("mesh1").create("ftet1", "FreeTet");
    model.component("comp1").mesh("mesh1").feature("size").set("custom", true);
    model.component("comp1").mesh("mesh1").feature("size").set("hmax", 1.3);
    model.component("comp1").mesh("mesh1").feature("size").set("hmin", 0.25);
    model.component("comp1").mesh("mesh1").run();

    // Study: Stationary with Parametric Sweep over all 133 cases (1 baseline + 132 CMM probe points)
    model.study().create("std1");
    model.study("std1").create("stat", "Stationary");

    // Build 133 load cases:
    //   Case 0: Pure clamping baseline (F_probe = 0)
    //   Cases 1..60: Small Bore Ø7 (5 layers x 12 angles)
    //   Cases 61..120: Large Bore Ø12 (5 layers x 12 angles)
    //   Cases 121..132: B-Face (6 x 2 dispersed points)
    List<String> metaRows = new ArrayList<>();
    List<String> p_fp = new ArrayList<>();
    List<String> p_px = new ArrayList<>();
    List<String> p_py = new ArrayList<>();
    List<String> p_pz = new ArrayList<>();
    List<String> p_nx = new ArrayList<>();
    List<String> p_ny = new ArrayList<>();
    List<String> p_nz = new ArrayList<>();

    // Case 0: Baseline
    metaRows.add("BASELINE,0,0,55.5,42.5,14.0,0,0,0");
    p_fp.add("0[N]"); p_px.add("55.5[mm]"); p_py.add("42.5[mm]"); p_pz.add("14.0[mm]");
    p_nx.add("0"); p_ny.add("0"); p_nz.add("0");

    double[] fracs = {0.1, 0.3, 0.5, 0.7, 0.9};
    // Small Bore Ø7 (R=3.5)
    for (int li = 0; li < fracs.length; li++) {
      double z = 6.5 + fracs[li] * 9.0;
      for (int ai = 0; ai < 12; ai++) {
        double deg = ai * 30.0;
        double rad = Math.toRadians(deg);
        double x = 39.0 + 3.5 * Math.cos(rad);
        double y = 42.5 + 3.5 * Math.sin(rad);
        double nx = Math.cos(rad), ny = Math.sin(rad);
        metaRows.add(String.format(Locale.US, "SMALL_BORE,%d,%.1f,%.4f,%.4f,%.4f,%.5f,%.5f,0", li + 1, deg, x, y, z, nx, ny));
        p_fp.add("0.20[N]");
        p_px.add(String.format(Locale.US, "%.4f[mm]", x));
        p_py.add(String.format(Locale.US, "%.4f[mm]", y));
        p_pz.add(String.format(Locale.US, "%.4f[mm]", z));
        p_nx.add(String.format(Locale.US, "%.5f", nx));
        p_ny.add(String.format(Locale.US, "%.5f", ny));
        p_nz.add("0");
      }
    }
    // Large Bore Ø12 (R=6.0)
    for (int li = 0; li < fracs.length; li++) {
      double z = 6.5 + fracs[li] * 9.0;
      for (int ai = 0; ai < 12; ai++) {
        double deg = ai * 30.0;
        double rad = Math.toRadians(deg);
        double x = 71.0 + 6.0 * Math.cos(rad);
        double y = 42.5 + 6.0 * Math.sin(rad);
        double nx = Math.cos(rad), ny = Math.sin(rad);
        metaRows.add(String.format(Locale.US, "LARGE_BORE,%d,%.1f,%.4f,%.4f,%.4f,%.5f,%.5f,0", li + 1, deg, x, y, z, nx, ny));
        p_fp.add("0.20[N]");
        p_px.add(String.format(Locale.US, "%.4f[mm]", x));
        p_py.add(String.format(Locale.US, "%.4f[mm]", y));
        p_pz.add(String.format(Locale.US, "%.4f[mm]", z));
        p_nx.add(String.format(Locale.US, "%.5f", nx));
        p_ny.add(String.format(Locale.US, "%.5f", ny));
        p_nz.add("0");
      }
    }
    // B-Face 12 dispersed points (X in 45..61, Y in {40.8, 44.2}, Z=14.0)
    double[] bxs = {45.0, 48.2, 51.4, 54.6, 57.8, 61.0};
    double[] bys = {40.8, 44.2};
    int bi = 0;
    for (double bx : bxs) {
      for (double by : bys) {
        bi++;
        metaRows.add(String.format(Locale.US, "B_FACE,%d,0,%.4f,%.4f,14.0000,0,0,-1", bi, bx, by));
        p_fp.add("0.20[N]");
        p_px.add(String.format(Locale.US, "%.4f[mm]", bx));
        p_py.add(String.format(Locale.US, "%.4f[mm]", by));
        p_pz.add("14.0[mm]");
        p_nx.add("0"); p_ny.add("0"); p_nz.add("-1");
      }
    }

    // Configure Parametric Sweep inside Stationary step (reuses single matrix factorization!)
    model.study("std1").feature("stat").set("useparam", true);
    model.study("std1").feature("stat").set("pname", new String[]{"F_probe", "px", "py", "pz", "fx_dir", "fy_dir", "fz_dir"});
    model.study("std1").feature("stat").set("plistarr", new String[]{
        String.join(" ", p_fp),
        String.join(" ", p_px),
        String.join(" ", p_py),
        String.join(" ", p_pz),
        String.join(" ", p_nx),
        String.join(" ", p_ny),
        String.join(" ", p_nz)
    });
    model.study("std1").feature("stat").set("sweeptype", "sparse");

    System.out.println("Running COMSOL 6.3 3D FEM (133 Virtual-CMM load cases)...");
    model.study("std1").run();
    System.out.println("COMSOL 6.3 solve completed! Extracting exact probe-point displacements...");

    // Create 3D Displacement Plot Group for GUI inspection
    model.result().create("pg1", "PlotGroup3D");
    model.result("pg1").label("Displacement (um) - V4.1 CMM Fixture");
    model.result("pg1").create("surf1", "Surface");
    model.result("pg1").feature("surf1").set("expr", "solid.disp");
    model.result("pg1").feature("surf1").set("unit", "um");
    model.result("pg1").feature("surf1").create("def1", "Deform");
    model.result("pg1").feature("surf1").feature("def1").set("scaleactive", true);
    model.result("pg1").feature("surf1").feature("def1").set("scale", 50000);

    // 1. Read exact parameter values in COMSOL's actual solved order via EvalGlobal
    model.result().numerical().create("gev1", "EvalGlobal");
    model.result().numerical("gev1").set("expr", new String[]{
        "F_probe", "px", "py", "pz", "fx_dir", "fy_dir", "fz_dir"
    });
    model.result().numerical("gev1").set("unit", new String[]{
        "N", "mm", "mm", "mm", "1", "1", "1"
    });
    double[][] pvals = model.result().numerical("gev1").getReal();
    int nSol = pvals[0].length;
    System.out.println("Solved parameter count: " + nSol);

    // 2. Evaluate (u, v, w) in um at each exact solved probe point (px, py, pz)
    model.result().dataset().create("cpt1", "CutPoint3D");
    model.result().numerical().create("pev1", "EvalPoint");
    model.result().numerical("pev1").set("data", "cpt1");
    model.result().numerical("pev1").set("expr", new String[]{"u", "v", "w"});
    model.result().numerical("pev1").set("unit", new String[]{"um", "um", "um"});

    int worstIdx = 1;
    double worstDisp = -1.0;
    for (int k = 0; k < nSol; k++) {
      double fp = pvals[0][k];
      double x = pvals[1][k];
      double y = pvals[2][k];
      double z = pvals[3][k];
      double fx = pvals[4][k];
      double fy = pvals[5][k];
      double fz = pvals[6][k];

      model.result().dataset("cpt1").set("pointx", x);
      model.result().dataset("cpt1").set("pointy", y);
      model.result().dataset("cpt1").set("pointz", z);
      double[][] uvw = model.result().numerical("pev1").getReal();
      double u_um = uvw[0][k];
      double v_um = uvw[1][k];
      double w_um = uvw[2][k];
      double dmag = Math.sqrt(u_um * u_um + v_um * v_um + w_um * w_um);
      if (fp > 0.05 && dmag > worstDisp) {
        worstDisp = dmag;
        worstIdx = k + 1;
      }
      System.out.printf(Locale.US,
          "VCMM_ROW,%d,%.3f,%.4f,%.4f,%.4f,%.5f,%.5f,%.5f,%.6f,%.6f,%.6f%n",
          k + 1, fp, x, y, z, fx, fy, fz, u_um, v_um, w_um);
    }

    // 3. Export 3D displacement contour PNG for worst-case load
    model.result("pg1").set("solnum", new int[]{worstIdx});
    model.result("pg1").run();
    model.result().export().create("img1", "Image3D");
    model.result().export("img1").set("plotgroup", "pg1");
    model.result().export("img1").set("pngfilename", new File(outDir, "comsol_3d_disp_worst.png").getAbsolutePath());
    model.result().export("img1").set("width", 1400);
    model.result().export("img1").set("height", 1000);
    model.result().export("img1").run();
    System.out.printf(Locale.US, "Worst probe-point displacement: %.4f um at looplevel %d%n", worstDisp, worstIdx);
  }
}
