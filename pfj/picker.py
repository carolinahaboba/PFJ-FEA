"""Pick the soft-tissue landmark points on the segmentations (no MRI needed).

    python -m pfj pick <case>            interactive 3D window (pyvista)
    python -m pfj pick <case> --image    only save an image of the current/proposed points

All four point sets (4 points each) start from an automatic proposal, or from the points
saved last time. Drag the spheres to edit them. The patellar tendon and the VI are rebuilt
and shown every time a point is released. Save with the S key: the points are written as
Slicer-style .fcsv files in <case>/picked_points/<SET>/, and pfj_case.yaml is pointed to
them. The original Slicer folders are not touched; delete the `points:` lines in
pfj_case.yaml to use them again.

Proposal rules (defaults measured on the hand-picked points of 1389; all in `picking:`):
  RF      row of 4 points, `rf_below_top` mm below the top of the femur segmentation and
          `rf_anterior` mm in front of the femur's anterior surface; width `rf_width` mm,
          centred on the patella (medio-laterally). Not snapped (RF is in the soft tissue).
  INFPAT  row on the anterior surface of the patella, `infpat_above_low` mm above its lowest
          point; width = `pat_width_frac` x patella width.
  SUPPAT  same, `suppat_below_top` mm below the top of the patella.
  TIBTUB  row on the anterior surface of the tibia, `tibtub_below_top` mm below the top of
          the tibia, centred on the most anterior point (tubercle); width `tibtub_width` mm.
Bone points land on the bone surface when released (projected along the viewing direction).
"""
import os

import numpy as np
from scipy.spatial import cKDTree

from . import config, io, soft_tissue

SETS = ("RF", "INFPAT", "SUPPAT", "TIBTUB")
COLORS = {"RF": "#d62728", "INFPAT": "#1f77b4", "SUPPAT": "#2ca02c", "TIBTUB": "#ff7f0e"}
BONE = {"RF": None, "INFPAT": "patella", "SUPPAT": "patella", "TIBTUB": "tibia"}
SAVE_DIR = "picked_points"
DEFAULTS = {"rf_below_top": 1.0, "rf_anterior": 13.0, "rf_width": 23.0,
            "infpat_above_low": 4.0, "suppat_below_top": 9.0, "pat_width_frac": 0.36,
            "tibtub_below_top": 25.5, "tibtub_width": 23.0}
ANT = np.array([0.0, -1.0, 0.0])          # anterior in LPS scan coordinates


# --------------------------------------------------------------------------- geometry
def _anterior_row(V, z0, xs, slab=1.5, half=1.5):
    """Most anterior vertex of V near each (x, z0)."""
    out = []
    S = V[np.abs(V[:, 2] - z0) < slab]
    if len(S) == 0:
        S = V[np.argsort(np.abs(V[:, 2] - z0))[:200]]
    for x in xs:
        m = S[np.abs(S[:, 0] - x) < half]
        if len(m) == 0:
            m = S[np.argsort(np.abs(S[:, 0] - x))[:20]]
        p = m[np.argmax(m @ ANT)]
        out.append([x, p[1], z0])
    return np.array(out)


def proposals(bones, opts=None):
    """Automatic first guess of the 4 x 4 points."""
    o = dict(DEFAULTS)
    o.update(opts or {})
    F, P, T = bones["femur"], bones["patella"], bones["tibia"]
    out = {}
    # patella rows
    pw = P[:, 0].max() - P[:, 0].min()
    for name, z0 in (("INFPAT", P[:, 2].min() + o["infpat_above_low"]),
                     ("SUPPAT", P[:, 2].max() - o["suppat_below_top"])):
        S = P[np.abs(P[:, 2] - z0) < 1.5]
        c = 0.5 * (S[:, 0].min() + S[:, 0].max())
        xs = c + np.linspace(-0.5, 0.5, 4) * o["pat_width_frac"] * pw
        out[name] = _anterior_row(P, z0, xs)
    # tibial tubercle
    z0 = T[:, 2].max() - o["tibtub_below_top"]
    S = T[np.abs(T[:, 2] - z0) < 1.5]
    c = S[np.argmax(S @ ANT), 0]
    xs = c + np.linspace(-0.5, 0.5, 4) * o["tibtub_width"]
    out["TIBTUB"] = _anterior_row(T, z0, xs)
    # RF: in front of the top of the femur
    z0 = F[:, 2].max() - o["rf_below_top"]
    top = F[F[:, 2] > F[:, 2].max() - 5]
    c = P[:, 0].mean()
    xs = c + np.linspace(-0.5, 0.5, 4) * o["rf_width"]
    rows = []
    for x in xs:
        m = top[np.abs(top[:, 0] - x) < 2.0]
        front = (m @ ANT).max() if len(m) else (top @ ANT).max()
        rows.append([x, -(front + o["rf_anterior"]), z0])        # y = -(anterior coordinate)
    out["RF"] = np.array(rows)
    return out


def snap(name, p, trees):
    b = BONE[name]
    if b is None:
        return np.asarray(p, float)
    d, k = trees[b][0].query(p)
    return trees[b][1][k].copy()


def build_preview(pts, bones, cfg):
    """Patellar tendon + VI from the current points (same code as the build)."""
    p = dict(cfg["soft_tissue"])
    p["vi_source"] = "RF"
    if p.get("vi_ap_shift") is None:
        p["vi_ap_shift"] = 10.0
    sorted_pts = {k: v[np.argsort(v[:, 2], kind="stable")] for k, v in pts.items()}
    return soft_tissue.build(sorted_pts, bones["patella"], bones["tibia"], bones["femur_cart"], p)


# --------------------------------------------------------------------------- files
def load_bones(cfg):
    f = cfg["files"]
    return {"femur": io.stl_points(f["femur_bone_stl"]),
            "femur_cart": io.stl_points(f["femur_cart_stl"]),
            "patella": io.stl_points(f["patella_bone_stl"]),
            "tibia": io.stl_points(f["tibia_stl"])}


def meshes(cfg):
    import pyvista as pv
    out = {}
    for key, k in (("femur", "femur_bone_stl"), ("femur_cart", "femur_cart_stl"),
                   ("patella", "patella_bone_stl"), ("patella_cart", "patella_cart_stl"),
                   ("tibia", "tibia_stl")):
        nodes, tris = io.stl_mesh(cfg["files"][k])
        faces = np.column_stack([np.full(len(tris), 3), tris]).ravel()
        out[key] = pv.PolyData(nodes, faces)
    return out


def saved_points(case_dir):
    d = os.path.join(case_dir, SAVE_DIR)
    if not all(os.path.isdir(os.path.join(d, s)) for s in SETS):
        return None
    return {s: io.read_points_folder(os.path.join(d, s)) for s in SETS}


def slicer_points(case_dir):
    """The original (Slicer) point folders RF/INFPAT/SUPPAT/TIBTUB of the case, if any (shown
    as small dark dots for comparison)."""
    import re
    norm = lambda x: re.sub(r"[\s_\-]", "", x).upper()
    sub = {norm(x): os.path.join(case_dir, x) for x in os.listdir(case_dir)
           if os.path.isdir(os.path.join(case_dir, x))}
    out = {}
    for s in SETS:
        p = sub.get(s)
        if p:
            try:
                out[s] = io.read_points_folder(p)
            except Exception:
                pass
    return out


def write_points(case_dir, pts):
    d = os.path.join(case_dir, SAVE_DIR)
    for s in SETS:
        sd = os.path.join(d, s)
        os.makedirs(sd, exist_ok=True)
        for f in os.listdir(sd):
            if f.endswith(".fcsv"):
                os.remove(os.path.join(sd, f))
        for i, p in enumerate(pts[s][np.argsort(pts[s][:, 2], kind="stable")], 1):
            with open(os.path.join(sd, "%s_%d.fcsv" % (s, i)), "w") as fh:
                fh.write("# Markups fiducial file version = 4.11\n"
                         "# CoordinateSystem = LPS\n"
                         "# columns = id,x,y,z,ow,ox,oy,oz,vis,sel,lock,label,desc,"
                         "associatedNodeID\n")
                fh.write("%s_%d,%.4f,%.4f,%.4f,0,0,0,1,1,1,0,%s-%d,,\n"
                         % (s, i, p[0], p[1], p[2], s, i))
    for s in SETS:
        config.set_case_value(case_dir, "points", s, "%s/%s" % (SAVE_DIR, s))
    return d


# --------------------------------------------------------------------------- display
def _lines(arr):
    import pyvista as pv
    nT, nN, _ = arr.shape
    pts = arr.reshape(-1, 3)
    cells = []
    for i in range(nT):
        cells += [nN] + list(range(i * nN, (i + 1) * nN))
    return pv.PolyData(pts, lines=np.array(cells))


def _scene(pl, M):
    pl.add_mesh(M["femur"], color="#e8e2d6", opacity=1.0, smooth_shading=True)
    pl.add_mesh(M["femur_cart"], color="#8fb8c9", opacity=0.6, smooth_shading=True)
    pl.add_mesh(M["patella"], color="#e8e2d6", smooth_shading=True)
    pl.add_mesh(M["patella_cart"], color="#8fb8c9", opacity=0.6, smooth_shading=True)
    pl.add_mesh(M["tibia"], color="#e8e2d6", opacity=0.9, smooth_shading=True)


def _camera_front(pl, bones):
    c = np.vstack([bones["femur"], bones["tibia"]]).mean(0)
    pl.camera.focal_point = c
    pl.camera.position = c + np.array([0, -320.0, 0])       # from the front (anterior = -y)
    pl.camera.up = (0, 0, 1)


def image(cfg, pts, path, previous=None, size=(1500, 900)):
    """Front and side view of the points + tendon/VI preview, saved as PNG."""
    import pyvista as pv
    bones = load_bones(cfg)
    M = meshes(cfg)
    st = build_preview(pts, bones, cfg)
    pl = pv.Plotter(shape=(1, 2), off_screen=True, window_size=size)
    for j, view in enumerate(("front", "side")):
        pl.subplot(0, j)
        _scene(pl, M)
        pl.add_mesh(_lines(st["tendon"]), color="#7b3f00", line_width=2)
        pl.add_mesh(_lines(st["vi"]), color="#b8860b", line_width=2)
        for s in SETS:
            pl.add_mesh(pv.PolyData(pts[s]).glyph(geom=pv.Sphere(radius=1.6), scale=False),
                        color=COLORS[s])
            if previous and s in previous:
                pl.add_mesh(pv.PolyData(previous[s]).glyph(geom=pv.Sphere(radius=1.0),
                                                           scale=False), color="#333333")
        _camera_front(pl, bones)
        if view == "side":
            c = np.array(pl.camera.focal_point)
            side = 1.0 if str(cfg.get("side") or "L").upper() == "L" else -1.0   # lateral side
            pl.camera.position = c + np.array([320.0 * side, 0, 0])
        pl.add_text("%s view" % view, font_size=10)
    pl.subplot(0, 0)
    legend = [["%s" % s, COLORS[s]] for s in SETS] + [["tendon", "#7b3f00"], ["VI", "#b8860b"]]
    if previous:
        legend.append(["previous (Slicer)", "#333333"])
    pl.add_legend(legend, bcolor="white", size=(0.22, 0.25))
    pl.screenshot(path)
    pl.close()
    return path


def interactive(cfg, start, previous=None, _test=False):
    """Draggable spheres; tendon/VI rebuilt on release. Buttons: SAVE, RESET."""
    import pyvista as pv
    bones = load_bones(cfg)
    M = meshes(cfg)
    trees = {b: (cKDTree(bones[b]), bones[b]) for b in ("patella", "tibia")}
    prop = proposals(bones, cfg.get("picking"))
    pts = {s: start[s].astype(float).copy() for s in SETS}
    order = [(s, i) for s in SETS for i in range(4)]
    pl = pv.Plotter(window_size=(1400, 950), off_screen=_test,
                    title="PFJ-FEA - landmark points (case %s)" % cfg["id"])
    _scene(pl, M)
    actors = {}

    def redraw():
        for k in ("tendon", "vi"):
            if k in actors:
                pl.remove_actor(actors[k])
        try:
            st = build_preview(pts, bones, cfg)
            actors["tendon"] = pl.add_mesh(_lines(st["tendon"]), color="#7b3f00", line_width=3)
            actors["vi"] = pl.add_mesh(_lines(st["vi"]), color="#b8860b", line_width=3)
            msg = "tendon + VI updated"
        except Exception as e:                                   # keep the window alive
            msg = "cannot build tendon/VI with these points: %s" % e
        actors["msg"] = pl.add_text(msg, position="lower_left", font_size=9, name="msg")

    widgets = []

    def project(s, point):
        """Bone points land on the bone surface along the viewing direction (what you see
        is where it goes); nearest surface point if the line misses the bone."""
        b = BONE[s]
        if b is None:
            return np.asarray(point, float)
        cam = np.array(pl.camera.position)
        d = np.asarray(point) - cam
        d /= np.linalg.norm(d)
        hits, _ = M[b].ray_trace(np.asarray(point) - 200 * d, np.asarray(point) + 200 * d)
        if len(hits):
            return hits[np.argmin(np.linalg.norm(hits - cam, axis=1))]   # visible side
        return snap(s, point, trees)

    def moved(point, idx, widget):
        s, i = order[idx]
        q = project(s, np.asarray(point))
        pts[s][i] = q
        widget.SetCenter(q)
        redraw()

    centers = np.vstack([pts[s] for s in SETS])
    colors = [COLORS[s] for s, _ in order]
    w = pl.add_sphere_widget(callback=moved, center=centers, radius=1.8, color=colors,
                             pass_widget=True, test_callback=False)
    widgets.extend(w if isinstance(w, list) else [w])
    if previous:
        for s, v in previous.items():
            pl.add_mesh(pv.PolyData(v).glyph(geom=pv.Sphere(radius=1.0), scale=False),
                        color="#333333")

    def save():
        d = write_points(cfg["case_dir"], pts)
        image(cfg, pts, os.path.join(d, "picked_points.png"), previous)
        pl.add_text("SAVED in %s - you can close the window" % d, position="upper_right",
                    font_size=10, name="saved", color="green")
        print("Saved points in %s (and pfj_case.yaml now uses them)" % d)

    def reset():
        for k, (s, i) in enumerate(order):
            pts[s][i] = prop[s][i]
            widgets[k].SetCenter(prop[s][i])
        redraw()

    def button(fn, label, y, color):
        pl.add_checkbox_button_widget(lambda state: fn(), value=False, position=(15, y),
                                      size=34, color_on=color, color_off=color)
        pl.add_text(label, position=(60, y + 6), font_size=11)
    button(save, "SAVE points", 90, "green")
    button(reset, "RESET to the automatic proposal", 40, "grey")
    legend = [[s, COLORS[s]] for s in SETS] + [["tendon", "#7b3f00"], ["VI", "#b8860b"]]
    if previous:
        legend.append(["previous (Slicer)", "#333333"])
    pl.add_legend(legend, bcolor="white", size=(0.16, 0.2), loc="upper left")
    pl.add_text("Drag the spheres with the left mouse button - tendon and VI update on release.\n"
                "Rotate: left-drag on empty space; zoom: wheel. Close the window when done "
                "(only SAVE writes the points).", position="upper_right", font_size=9)
    redraw()
    _camera_front(pl, bones)
    if _test:                                    # automated test: no window
        return {"plotter": pl, "widgets": widgets, "pts": pts, "save": save, "reset": reset,
                "moved": moved, "bones": bones}
    pl.show()
