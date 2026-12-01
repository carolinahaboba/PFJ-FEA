"""Command line:  python -m pfj <command> <case folder> [more case folders] [options]

  build    everything up to run-ready Job files (+ qc_model.png, build_report.txt)
  run      run the Abaqus job(s)
  post     extraction scripts on the .odb + tables (CSV) + GIF + 15-degree window figures
  all      build + run + post
  sculpt   write the Sculpt inputs (.i + .diatom) from the STLs and run Sculpt + epu
  softtissue   only the ST.m replacement (soft_tissue_####.inp + plane_####.inp)
  cae      (optional) Job-####.inp -> model-####.cae to look at it in Abaqus/CAE
  report   tables + figures from existing CSV folders (e.g. older patients), see --help
  fixsurface  troubleshooting: Abaqus "...CARTILAGEART ... complex intersections and/or
           discontinuous normals" error -> rebuild with the articular surface repaired
  fix-condyles     troubleshooting 1: distorted femoral cartilage at the condyles (plane)
  fix-pfcartilage  troubleshooting 2: distorted patellar/femoral cartilage elements
  fix-penetration  troubleshooting 3: patella inside the femur at the start
                   (all: add --check-only to only look; see docs/TROUBLESHOOTING.md)
  pick     pick / edit the landmark points on the segmentations (3D window, needs pyvista)
  matchmanual  validation: variant HandMatch = automatic model with the manual choices of a
           hand-built job:  matchmanual <case> --manual "<hand-built Job-####.inp>"
  compare  hand-built model vs automated model:  compare <case> --manual "<folder or .odb>"

Options
  --side L|R            knee side (asked at the start if not given and not in pfj_case.yaml)
  --variants NoTTO,TTO  model variants (default: the case file, normally NoTTO only)
  --cpus 18             Abaqus CPUs (otherwise asked when run / all starts; Enter = 18)

The knee side is always asked/confirmed at the very beginning and saved in the case's
pfj_case.yaml, so it is asked only once per patient.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

from . import config, pipeline

HERE = os.path.dirname(os.path.abspath(__file__))
ABQ_DIR = os.path.join(os.path.dirname(HERE), "abaqus")
POST_SCRIPTS = ["extract_grid_pressure.py", "dump_pf_femur.py", "dump_pf_patella.py"]


# --------------------------------------------------------------------------- helpers
def _abaqus(cfg, args, cwd):
    cmd = [cfg["abaqus"]["command"]] + args
    print(">>", " ".join(cmd), "   (in %s)" % cwd, flush=True)
    if os.name == "nt":                          # abaqus/abq2024 are .bat files on Windows
        r = subprocess.run(" ".join('"%s"' % c if " " in c else c for c in cmd), cwd=cwd,
                           shell=True)
    else:
        r = subprocess.run(cmd, cwd=cwd)
    if r.returncode != 0:
        raise SystemExit("Abaqus command failed (exit %d)" % r.returncode)


def ask_side(case, cli_side):
    """Knee side first, before anything else runs."""
    cfg = config.load_case(case)
    if cli_side:
        side = cli_side.upper()
    elif str(cfg["side"]).upper() in ("L", "R"):
        side = str(cfg["side"]).upper()
        print("Case %s: knee side %s (from pfj_case.yaml)" % (cfg["id"], side))
        return side
    else:
        hint = ""
        try:
            hint = pipeline.landmarks.detect_side(pipeline.read_points(cfg)) or ""
        except Exception:
            pass
        while True:
            a = input("Case %s (%s): is this a LEFT or RIGHT knee? [L/R]%s: "
                      % (cfg["id"], os.path.basename(cfg["case_dir"]),
                         ("  (VM/VL points suggest %s)" % hint) if hint else "")).strip().upper()
            if a in ("L", "R", "LEFT", "RIGHT"):
                side = a[0]
                break
    if side not in ("L", "R"):
        raise SystemExit("side must be L or R")
    path = config.save_side(cfg["case_dir"], side)
    print("Case %s: knee side %s (saved in %s)" % (cfg["id"], side, path))
    return side


def variants_of(cfg, cli):
    v = cli.split(",") if cli else cfg["variants"]
    return [x.strip() for x in v if x.strip()]


def each_variant(case, a):
    cfg = config.load_case(case)
    for name in variants_of(cfg, a.variants):
        yield config.variant_cfg(cfg, name)


# --------------------------------------------------------------------------- commands
def cmd_build(case, a):
    for v in each_variant(case, a):
        pipeline.build(v)


def cmd_softtissue(case, a):
    from .soft_tissue import write_legacy_inp
    for v in each_variant(case, a):
        os.makedirs(v["out_dir"], exist_ok=True)
        st = pipeline.build_soft_tissue(v, pipeline.read_points(v))
        p1 = os.path.join(v["out_dir"], "soft_tissue_%s.inp" % v["id"])
        p2 = os.path.join(v["out_dir"], "plane_%s.inp" % v["id"])
        write_legacy_inp(st, p1, p2)
        print("Wrote", p1, "and", p2)


def ask_cpus(a):
    """Number of CPUs for Abaqus, asked once at the start of run / all."""
    if a.cpus:
        return a.cpus
    default = int(config.DEFAULTS["abaqus"]["cpus"])
    while True:
        ans = input("Number of CPUs for Abaqus [press Enter for %d]: " % default).strip()
        if not ans:
            return default
        if ans.isdigit() and int(ans) > 0:
            return int(ans)
        print("  please type a whole number, e.g. 18")


def cmd_run(case, a):
    for v in each_variant(case, a):
        cpus = a.cpus or int(v["abaqus"]["cpus"])
        args = ["job=%s" % v["job"], "cpus=%d" % cpus, "interactive",
                "ask_delete=OFF"]
        if v["abaqus"].get("double_precision"):
            args.append("double=both")
        _abaqus(v, args, v["out_dir"])


def _extract(cfg, work_dir):
    """Copy the extraction scripts into work_dir (which has pfj_config.py) and run them."""
    for s in ["pfj_common.py", "inspect_contacts.py"] + POST_SCRIPTS:
        shutil.copy(os.path.join(ABQ_DIR, "post", s), os.path.join(work_dir, s))
    for s in POST_SCRIPTS:
        _abaqus(cfg, ["python", s], work_dir)


def _has_csvs(folder):
    import glob
    return bool(glob.glob(os.path.join(folder, "peak_track*.csv")))


def cmd_post(case, a):
    from . import results
    folders, side, axes, last = {}, None, None, None
    for v in each_variant(case, a):
        out = v["out_dir"]
        if not a.skip_extract:
            _extract(v, out)
        meta = json.load(open(os.path.join(out, "pfj_meta.json")))
        folders[v["variant"]] = os.path.join(out, "OUT")
        side, axes, last = meta["side"], meta["femur_axes"], v
    names = list(folders)
    # NoTTO (+TTO) share pfj_out/results; any other set of variants gets its own folder so it
    # never overwrites those tables
    res = os.path.join(last["out_root"], "results" if set(names) <= {"NoTTO", "TTO"} and
                       "NoTTO" in names else "results_" + "_".join(names))
    print("Results for case %s -> %s" % (last["id"], res))
    results.analyse(folders, side, pipeline.patient_label(last), res, femur_axes=axes,
                    pf_cutoff_mm=last["results"]["pf_cutoff_mm"],
                    make_figures=last["results"]["figures"], group=last["results"]["group"])


SCULPT_I = """$ Input file written by PFJ-FEA (same settings as the Cubit Sculpt panel of the SOP)

BEGIN SCULPT

  align = true
  cell_size = %(cell)f
  gen_sidesets = variable
  pillow_surfaces = true
  exodus_file = %(name)s
  diatom_file = %(name)s.diatom

END SCULPT
"""

SCULPT_DIATOM = """  diatoms
    package 'Volume_1'
      material 1
      insert stl
        FILE = '%s'
      endinsert
    endp
    package 'Volume_2'
      material 2
      insert stl
        FILE = '%s'
      endinsert
    endp
  enddia
"""


def write_sculpt_inputs(cfg, stem, overwrite=False):
    """femur_####.i + .diatom + ASCII copies of the bone/cartilage STLs (Sculpt cannot read
    binary STL; Cubit used to write these copies as <name>_Volume_1/2.stl). No Cubit needed.
    An .i file made by Cubit is kept unless overwrite=True."""
    from .io import write_ascii_stl
    name = "%s_%s" % (stem, cfg["id"])
    d = cfg["case_dir"]
    i_path = os.path.join(d, name + ".i")
    if os.path.exists(i_path) and not overwrite:
        if "PFJ-FEA" not in open(i_path).read():
            print("  using existing (Cubit) %s" % os.path.basename(i_path))
            return
    f = cfg["files"]
    bone, cart = ((f["femur_bone_stl"], f["femur_cart_stl"]) if stem == "femur"
                  else (f["patella_bone_stl"], f["patella_cart_stl"]))
    vols = []
    for k, src in enumerate((bone, cart), start=1):
        dst = "%s_Volume_%d.stl" % (name, k)
        write_ascii_stl(src, os.path.join(d, dst), solid=dst[:-4])
        vols.append(dst)
    with open(i_path, "w") as fh:
        fh.write(SCULPT_I % {"cell": float(cfg["sculpt"]["cell_size"]), "name": name})
    with open(os.path.join(d, name + ".diatom"), "w") as fh:
        fh.write(SCULPT_DIATOM % tuple(vols))
    print("  wrote %s.i, %s.diatom, %s (bone) and %s (cartilage, ASCII STL)"
          % (name, name, vols[0], vols[1]))


def _n_contact_rows(folder):
    import glob
    f = sorted(glob.glob(os.path.join(folder, "patella_contact_raw*.csv")))
    if not f:
        return 0
    with open(f[0]) as fh:
        return max(0, sum(1 for line in fh if line.strip()) - 1)


def _inspect(cfg, work_dir):
    """inspect_contacts.py (read-only): instances, surfaces, which ones carry CPRESS > 0."""
    shutil.copy(os.path.join(ABQ_DIR, "post", "inspect_contacts.py"), work_dir)
    out = os.path.join(work_dir, "inspect_contacts.txt")
    print("Running inspect_contacts.py on that model (read-only) ...", flush=True)
    cmd = '"%s" python inspect_contacts.py' % cfg["abaqus"]["command"]
    with open(out, "w") as fh:
        subprocess.run(cmd if os.name == "nt" else cmd.replace('"', "").split(), cwd=work_dir,
                       shell=(os.name == "nt"), stdout=fh, stderr=subprocess.STDOUT)
    print(open(out).read())
    print("-> saved in", out)


def _pick_odb(path):
    import glob
    if os.path.isfile(path):
        return path
    odbs = sorted(glob.glob(os.path.join(path, "*.odb")))
    if not odbs:
        return None
    if len(odbs) == 1:
        return odbs[0]
    print("Several .odb files in %s:" % path)
    for i, o in enumerate(odbs, 1):
        print("  %d  %s" % (i, os.path.basename(o)))
    while True:
        k = input("Which one is the hand-built model? [1-%d]: " % len(odbs)).strip()
        if k.isdigit() and 1 <= int(k) <= len(odbs):
            return odbs[int(k) - 1]


def cmd_fixsurface(case, a):
    """Troubleshooting for the Abaqus error
      ***ERROR: Surface ASSEMBLY_FEMUR_1_CARTILAGEART specified under *CONTACT CLEARANCE
      ASSIGNMENT or *CONTACT INITIALIZATION ASSIGNMENT ... contains complex intersections
      and/or discontinuous normals.
    Rebuilds the job with the cartilage articular surfaces cleaned (non-manifold edges and
    vertices and sharp folds at the cartilage rim are left out of CARTILAGEART) and saves
    the setting in pfj_case.yaml so later builds keep it. See docs/TROUBLESHOOTING.md."""
    path = config.set_case_value(case, "mesh", "repair_articular", "true")
    print("Articular surface repair switched on for this case (saved in %s)" % path)
    for v in each_variant(case, a):
        pipeline.build(v)
    print("\nNow run the job again:  python -m pfj run <case>   (same --variants if you used them)")


def _ts_cfg(case, a):
    cfg = config.load_case(case)
    return config.variant_cfg(cfg, variants_of(cfg, a.variants)[0])


def cmd_fix_condyles(case, a):
    """Problem 1: distorted femoral cartilage elements at the condyles (tibial plane)."""
    from . import troubleshoot
    troubleshoot.fix_condyles(_ts_cfg(case, a), depth=a.depth, iterations=a.iterations,
                              check_only=a.check_only)


def cmd_fix_pfcartilage(case, a):
    """Problem 2: distorted elements between patellar and femoral cartilage."""
    from . import troubleshoot
    troubleshoot.fix_pfcartilage(_ts_cfg(case, a), iterations=a.iterations,
                                 femur_region="none" if a.patella_only else "trochlea",
                                 check_only=a.check_only)


def cmd_fix_penetration(case, a):
    """Problem 3: patellar cartilage inside the femoral cartilage at the start."""
    from . import troubleshoot
    t = troubleshoot.fix_penetration(_ts_cfg(case, a), clearance=a.clearance,
                                     check_only=a.check_only)
    if t is None:
        return
    path = config.set_case_value(case, "patella", "translate", "[%s]" % ", ".join(map(str, t)))
    print("Saved in %s; rebuilding ..." % path)
    for v in each_variant(case, a):
        pipeline.build(v)
    print("\nCheck qc_model.png, then:  python -m pfj run \"%s\"" % case)


def cmd_matchmanual(case, a):
    """Validation: variant HandMatch = the automatic model with the manual choices of a
    hand-built job (tendon/VI, patella position, femur axes, plane, MPFL)."""
    from . import match_manual
    if not a.manual or not a.manual.lower().endswith(".inp"):
        raise SystemExit('matchmanual needs --manual "<hand-built Job-####.inp>"')
    cfg = config.load_case(case)
    var, rep, _ = match_manual.match(cfg, a.manual)
    print("Hand-built job %s compared with case %s:" % (a.manual, cfg["id"]))
    for line in rep:
        print("  " + line)
    name = a.variant_name or "HandMatch"
    path = match_manual.write_variant(cfg["case_dir"], name, var)
    print("\nVariant %s written in %s" % (name, path))
    print("Next:\n  python -m pfj all \"%s\" --variants %s\n  python -m pfj compare \"%s\" "
          "--variants %s --manual \"<hand-built .odb, or pfj_out\\compare\\manual_OUT>\""
          % (case, name, case, name))


def cmd_pick(case, a):
    """Pick / edit the landmark points on the segmentations (3D window)."""
    from . import picker
    try:
        import pyvista  # noqa: F401
    except ImportError:
        raise SystemExit("The point picker needs pyvista. Install it once with:\n"
                         "  python -m pip install pyvista")
    cfg = config.load_case(case)
    bones = picker.load_bones(cfg)
    saved = picker.saved_points(cfg["case_dir"])
    start = saved or picker.proposals(bones, cfg.get("picking"))
    previous = picker.slicer_points(cfg["case_dir"])
    print("Starting from %s" % ("the points saved last time" if saved else "the automatic proposal"))
    if previous:
        print("Dark dots = the previous (Slicer) points %s" % sorted(previous))
    if a.image:
        d = os.path.join(cfg["out_root"])
        os.makedirs(d, exist_ok=True)
        path = picker.image(cfg, start, os.path.join(d, "points_preview.png"), previous)
        print("Image saved: %s" % path)
        return
    picker.interactive(cfg, start, previous)


def cmd_compare(case, a):
    """Hand-built model (its .odb or its extraction CSVs) vs one or more automatic variants:
    compare <case> --manual <...> [--variants NoTTO,HandMatch,AutoPoints]"""
    from . import compare
    if not a.manual:
        raise SystemExit('compare needs --manual "<folder with the hand-built .odb or its CSVs>"')
    cfg0 = config.load_case(case)
    vs = []
    for n in variants_of(cfg0, a.variants):
        try:
            vs.append(config.variant_cfg(cfg0, n))
        except KeyError:                          # not defined any more, but results exist
            if not os.path.isdir(os.path.join(cfg0["out_root"], n)):
                raise
            x = dict(config.variant_cfg(cfg0, "NoTTO"))
            x.update(variant=n, out_dir=os.path.join(cfg0["out_root"], n),
                     job="Job-%s_%s" % (cfg0["id"], n))
            vs.append(x)
    v = vs[0]
    base = os.path.join(v["out_root"], "compare")          # hand-built extraction lives here
    names = [x["variant"] for x in vs]
    # automatic models: CSVs from `post`, or extract them now
    autos = []
    for x in vs:
        meta_p = os.path.join(x["out_dir"], "pfj_meta.json")
        if not os.path.exists(meta_p):
            raise SystemExit("%s not found: build / run variant %s first" % (meta_p, x["variant"]))
        out = os.path.join(x["out_dir"], "OUT")
        if not _has_csvs(out):
            if not os.path.exists(os.path.join(x["out_dir"], x["job"] + ".odb")):
                raise SystemExit("No results for variant %s: run  python -m pfj run "
                                 "--variants %s  first" % (x["variant"], x["variant"]))
            _extract(x, x["out_dir"])
        autos.append(("Auto" if x["variant"] == "NoTTO" else x["variant"], out, x))
    for item in (a.add or []):                         # models from other folders
        if "=" not in item:
            raise SystemExit('--add needs  Name=<folder>, e.g. --add "AutoAuto=C:\\...\\case_2"')
        name, _, folder = item.partition("=")
        folder = os.path.abspath(folder.strip().strip('"'))
        cands = [folder, os.path.join(folder, "OUT"),
                 os.path.join(folder, "pfj_out", "NoTTO", "OUT")]
        hit = next((c for c in cands if _has_csvs(c)), None)
        if hit is None:
            raise SystemExit("No extraction CSVs for %s in %s (looked in %s). Run  python -m pfj "
                             "post  on that folder first." % (name, folder, ", ".join(cands)))
        autos.append((name.strip(), hit, v))
        names.append(name.strip())
    cmp_dir = base if names == ["NoTTO"] else os.path.join(base, "_".join(names))
    os.makedirs(cmp_dir, exist_ok=True)
    meta = json.load(open(os.path.join(v["out_dir"], "pfj_meta.json")))

    # hand-built model: CSV folder (as-is) or .odb (extracted with the same scripts/settings)
    m = os.path.abspath(a.manual)
    if os.path.isdir(m) and _has_csvs(m):
        manual = m
    elif os.path.isdir(os.path.join(m, "OUT")) and _has_csvs(os.path.join(m, "OUT")):
        manual = os.path.join(m, "OUT")
    else:
        odb = _pick_odb(m)
        if odb is None:
            raise SystemExit("No .odb and no extraction CSVs (peak_track*.csv) in %s" % m)
        manual = os.path.join(base, "manual_OUT")
        if a.skip_extract and _has_csvs(manual):
            print("Using the hand-built CSVs extracted before:", manual)
        else:
            work = os.path.join(base, "manual_extract")
            os.makedirs(work, exist_ok=True)
            print("Hand-built model:", odb, "(the .odb is only read, nothing is written next to it)")
            pipeline.write_post_config(v, {"side": meta["side"]},
                                       os.path.join(work, "pfj_config.py"),
                                       odb=odb, out_dir=manual)
            _extract(v, work)
    for name, folder, x in [("hand-built", manual, v)] + autos:
        if _n_contact_rows(folder) == 0:
            print("\nThe %s model has NO contact pressure on the cartilage surfaces read by the "
                  "extraction (patella_contact_raw.csv is empty)." % name)
            work = (os.path.join(base, "manual_extract") if name == "hand-built"
                    else x["out_dir"])
            if os.path.exists(os.path.join(work, "pfj_config.py")):
                _inspect(v, work)
            raise SystemExit("Stopped. Send Claude the file %s"
                             % os.path.join(work, "inspect_contacts.txt"))
    print("Comparing  Manual = %s" % manual)
    for n, folder, _ in autos:
        print("           %-6s = %s" % (n, folder))
    compare.compare_many([("Manual", manual)] + [(n, f) for n, f, _ in autos], meta["side"],
                         pipeline.patient_label(v), cmp_dir, femur_axes=meta["femur_axes"],
                         pf_cutoff_mm=v["results"]["pf_cutoff_mm"], group=v["results"]["group"],
                         make_figures=v["results"]["figures"])


def cmd_sculpt(case, a):
    cfg = config.load_case(case)
    sc = cfg["sculpt"]
    for stem in ("femur", "patella"):
        i_file = "%s_%s.i" % (stem, cfg["id"])
        write_sculpt_inputs(cfg, stem, overwrite=a.new_sculpt_inputs)
        n = int(sc["processors"])
        for c in ([sc["sculpt"], "-j", str(n), sc["mpiexec"], "-i", i_file],
                  [sc["epu"], "-auto", "%s_%s.e.%d.0" % (stem, cfg["id"], n)]):
            print(">>", " ".join(c), flush=True)
            r = subprocess.run(c, cwd=cfg["case_dir"])
            if r.returncode != 0:
                raise SystemExit("%s failed (exit %d)" % (c[0], r.returncode))
    print("Done: femur_%s.e and patella_%s.e - `build` reads them directly" % (cfg["id"], cfg["id"]))


def cmd_cae(case, a):
    for v in each_variant(case, a):
        _abaqus(v, ["cae", "noGUI=%s" % os.path.join(ABQ_DIR, "inp_to_cae.py"), "--",
                    v["job"] + ".inp", v["job"].replace("Job-", "model-") + ".cae"], v["out_dir"])


COMMANDS = {"build": cmd_build, "run": cmd_run, "post": cmd_post, "sculpt": cmd_sculpt,
            "softtissue": cmd_softtissue, "cae": cmd_cae, "compare": cmd_compare,
            "fixsurface": cmd_fixsurface, "fix-condyles": cmd_fix_condyles,
            "fix-pfcartilage": cmd_fix_pfcartilage, "fix-penetration": cmd_fix_penetration,
            "matchmanual": cmd_matchmanual, "pick": cmd_pick}
NEEDS_SIDE = {"build", "softtissue", "all", "fixsurface", "fix-penetration"}


def cmd_report(a):
    """Tables + figures from existing CSV folders (no Abaqus)."""
    from . import results
    folders = {}
    for item in a.cases:
        name, _, path = item.partition("=") if "=" in item else ("NoTTO", "", item)
        folders[name] = path
    if not a.side:
        raise SystemExit("report needs --side L or R")
    out = a.out or os.path.join(list(folders.values())[0], "results")
    results.analyse(folders, a.side.upper(), a.patient or "P", out, group=a.group or "",
                    patella_flip={"auto": "auto", "yes": True, "no": False}[a.patella_flip])


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m pfj", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=list(COMMANDS) + ["all", "report"])
    ap.add_argument("cases", nargs="+", help="case folder(s); for report: [VARIANT=]csv_folder")
    ap.add_argument("--side", choices=["L", "R", "l", "r"])
    ap.add_argument("--variants", help="comma separated, e.g. NoTTO,TTO")
    ap.add_argument("--cpus", type=int, help="run/all: Abaqus CPUs (otherwise asked)")
    ap.add_argument("--new-sculpt-inputs", action="store_true",
                    help="sculpt: rewrite femur/patella .i + .diatom even if they exist")
    ap.add_argument("--skip-extract", action="store_true",
                    help="post: CSVs already exist in pfj_out/<variant>/OUT, only make results")
    ap.add_argument("--check-only", action="store_true",
                    help="fix-*: only report (mesh quality / penetration), change nothing")
    ap.add_argument("--iterations", type=int, default=10,
                    help="fix-condyles / fix-pfcartilage: smoothing iterations (default 10)")
    ap.add_argument("--depth", type=float, default=8.0,
                    help="fix-condyles: mm of distal femoral cartilage smoothed (default 8)")
    ap.add_argument("--patella-only", action="store_true",
                    help="fix-pfcartilage: smooth only the patellar cartilage")
    ap.add_argument("--clearance", type=float, default=0.1,
                    help="fix-penetration: gap left after moving the patella (mm, default 0.1)")
    ap.add_argument("--image", action="store_true",
                    help="pick: only save an image of the points (no window)")
    ap.add_argument("--variant-name", help="matchmanual: name of the variant (default HandMatch)")
    ap.add_argument("--manual", help="compare: folder (or .odb) of the hand-built model")
    ap.add_argument("--add", action="append",
                    help='compare: extra model from another folder, "Name=<case or CSV folder>" '
                         "(can be repeated)")
    ap.add_argument("--patient", help="report: patient label")
    ap.add_argument("--group", help="report: group label shown on the figures")
    ap.add_argument("--out", help="report: output folder")
    ap.add_argument("--patella-flip", choices=["auto", "yes", "no"], default="auto",
                    help="report: old CSVs may have mirrored patella columns (default: detect)")
    a = ap.parse_args(argv)
    if a.command == "report":
        return cmd_report(a)
    if a.side and len(a.cases) > 1:
        raise SystemExit("--side applies to one case at a time")
    # the knee side is settled first, for every case, before any long step starts
    if a.command in NEEDS_SIDE:
        for case in a.cases:
            ask_side(case, a.side)
    if a.command in ("run", "all"):                 # asked once, before anything runs
        a.cpus = ask_cpus(a)
        print("Abaqus will use %d CPUs" % a.cpus)
    for case in a.cases:
        for s in (["build", "run", "post"] if a.command == "all" else [a.command]):
            COMMANDS[s](case, a)


if __name__ == "__main__":
    sys.exit(main())
