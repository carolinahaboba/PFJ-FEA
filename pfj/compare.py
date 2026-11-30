"""Compare two models of the same knee (e.g. the hand-built model vs the automated one).

Both models go through exactly the same result definitions (results.py), with the same
femur axes and the same colour scale, so every difference comes from the models and not
from the post-processing.

Outputs (in out_dir):
  compare_curves_<patient>.png     curves vs flexion, patella and femur, both models
  compare_bands_<patient>.png      15-degree band values side by side
  compare_bands_<patient>.csv      band values: manual, auto, difference, % difference
  compare_cells_<patient>.csv      band x 3x3 cell pressures of both models
  compare_summary_<patient>.csv    per metric: means, mean difference, RMS difference, r
  compare_<patient>.txt            the same summary as readable text
  + the usual tables / GIFs / window figures of both models (same colour scale)
"""
import os

import numpy as np

from . import results

METRICS = [("force", "Contact force", "N"), ("area", "Contact area", "mm2"),
           ("mean_press", "Mean pressure", "MPa"), ("p95", "p95 pressure", "MPa"),
           ("max_press", "Max pressure", "MPa"),
           ("cop_pd_s", "CoP proximal-distal (0 distal, 1 proximal)", "norm"),
           ("cop_ml_s", "CoP medial-lateral (0 medial, 1 lateral)", "norm")]
BAND_METRICS = [("force", "N"), ("area", "mm2"), ("mean_press", "MPa"), ("p95", "MPa"),
                ("max_press", "MPa"), ("cop_pd", "norm"), ("cop_ml", "norm")]
GRID = np.arange(0.0, 90.01, 1.0)
COL_A, COL_B = "#8a8a8a", "#d9734b"


def _on_grid(flex, v):
    """Values at 0,1,...,90 degrees (linear interpolation, NaN where there is no contact)."""
    flex, v = np.asarray(flex, float), np.asarray(v, float)
    o = np.argsort(flex, kind="stable")
    flex, v = flex[o], v[o]
    out = np.full(len(GRID), np.nan)
    ok = np.isfinite(v)
    if ok.sum() < 2:
        return out
    inside = (GRID >= flex[ok].min()) & (GRID <= flex[ok].max())
    out[inside] = np.interp(GRID[inside], flex[ok], v[ok])
    # no interpolation across gaps without contact
    nearest = np.abs(flex[:, None] - GRID[None, :]).argmin(0)
    out[~ok[nearest]] = np.nan
    return out


def _stats(a, b):
    ok = np.isfinite(a) & np.isfinite(b)
    if ok.sum() < 3:
        return dict(mean_a=np.nan, mean_b=np.nan, diff=np.nan, pct=np.nan, rms=np.nan, r=np.nan,
                    n=int(ok.sum()))
    a, b = a[ok], b[ok]
    ma, mb = a.mean(), b.mean()
    r = np.corrcoef(a, b)[0, 1] if a.std() > 0 and b.std() > 0 else np.nan
    return dict(mean_a=ma, mean_b=mb, diff=mb - ma, pct=100 * (mb - ma) / ma if ma else np.nan,
                rms=float(np.sqrt(((b - a) ** 2).mean())), r=r, n=int(ok.sum()))


def _g(x):
    return "" if x is None or not np.isfinite(x) else "%.6g" % x


def compare(folder_a, folder_b, side, patient, out_dir, femur_axes=None, pf_cutoff_mm=5.0,
            names=("Manual", "Auto"), group="", make_figures=True):
    na, nb = names
    os.makedirs(out_dir, exist_ok=True)
    models = results.analyse({na: folder_a, nb: folder_b}, side, patient, out_dir,
                             femur_axes=femur_axes, pf_cutoff_mm=pf_cutoff_mm,
                             make_figures=make_figures, group=group)
    A, B = models[na], models[nb]

    # ---------------------------------------------------------------- curves
    curves, summary = {}, []
    for reg in ("patella", "femur"):
        for key, title, unit in METRICS:
            ca = _on_grid(A.flex, A.metrics[reg][key])
            cb = _on_grid(B.flex, B.metrics[reg][key])
            curves[reg, key] = (ca, cb)
            s = _stats(ca, cb)
            s.update(region=reg, metric=key, unit=unit, title=title)
            summary.append(s)

    # ---------------------------------------------------------------- bands
    band_rows, cell_rows = [], []
    for reg in ("patella", "femur"):
        for ba, bb in zip(A.bands[reg], B.bands[reg]):
            name = "%d-%d" % (ba["lo"], ba["hi"])
            for key, unit in BAND_METRICS:
                a, b = ba[key], bb[key]
                band_rows.append((reg, name, key, unit, a, b, b - a,
                                  100 * (b - a) / a if a and np.isfinite(a) else np.nan))
            for r in range(3):
                for c in range(3):
                    cell_rows.append((reg, name, r, c, results.ROWS[r], results.COLS[c],
                                      ba["cell_press"][r, c], bb["cell_press"][r, c]))
    cells = np.array([(x[6], x[7]) for x in cell_rows], float)
    cell_stats = {}
    for reg in ("patella", "femur"):
        m = np.array([x[0] == reg for x in cell_rows])
        both = m & ((cells[:, 0] > results.EMPTY) | (cells[:, 1] > results.EMPTY))
        cell_stats[reg] = _stats(cells[both, 0], cells[both, 1])
        cell_stats[reg]["agree_contact"] = float(np.mean(
            (cells[m, 0] > results.EMPTY) == (cells[m, 1] > results.EMPTY)))

    # ---------------------------------------------------------------- files
    with open(os.path.join(out_dir, "compare_bands_%s.csv" % patient), "w") as f:
        f.write("patient,region,band,metric,unit,%s,%s,diff_%s_minus_%s,pct_diff\n"
                % (na, nb, nb, na))
        for row in band_rows:
            f.write("%s,%s,%s,%s,%s,%s\n" % (patient, row[0], row[1], row[2], row[3],
                                             ",".join(_g(x) for x in row[4:])))
    with open(os.path.join(out_dir, "compare_cells_%s.csv" % patient), "w") as f:
        f.write("patient,region,band,row,col,row_name,col_name,press_%s_MPa,press_%s_MPa,diff_MPa\n"
                % (na, nb))
        for row in cell_rows:
            f.write("%s,%s,%s,%d,%d,%s,%s,%s,%s,%s\n" % ((patient,) + row[:6] + (
                _g(row[6]), _g(row[7]), _g(row[7] - row[6]))))
    with open(os.path.join(out_dir, "compare_summary_%s.csv" % patient), "w") as f:
        f.write("patient,region,metric,unit,n_angles,mean_%s,mean_%s,mean_diff,pct_diff,"
                "rms_diff,pearson_r\n" % (na, nb))
        for s in summary:
            f.write("%s,%s,%s,%s,%d,%s\n" % (patient, s["region"], s["metric"], s["unit"], s["n"],
                                             ",".join(_g(s[k]) for k in ("mean_a", "mean_b", "diff",
                                                                         "pct", "rms", "r"))))
        for reg, s in cell_stats.items():
            f.write("%s,%s,band_cell_pressure,MPa,%d,%s\n" % (
                patient, reg, s["n"], ",".join(_g(s[k]) for k in ("mean_a", "mean_b", "diff",
                                                                    "pct", "rms", "r"))))

    L = ["PFJ-FEA comparison - %s   (%s vs %s, knee %s)" % (patient, na, nb, side),
         "=" * 72,
         "Curves compared at every degree 0-90 (interpolated). diff = %s - %s." % (nb, na), ""]
    for reg in ("patella", "femur"):
        L.append("%s" % reg.upper())
        L.append("  %-16s %11s %11s %9s %8s %9s %6s" % ("metric", "mean " + na[:6],
                                                       "mean " + nb[:6], "diff", "diff%",
                                                       "RMS diff", "r"))
        for s in summary:
            if s["region"] != reg:
                continue
            L.append("  %-16s %11s %11s %9s %8s %9s %6s  %s" % (
                s["metric"], _g(s["mean_a"]), _g(s["mean_b"]), _g(s["diff"]),
                "" if not np.isfinite(s["pct"]) else "%.1f%%" % s["pct"], _g(s["rms"]),
                "" if not np.isfinite(s["r"]) else "%.3f" % s["r"], s["unit"]))
        cs = cell_stats[reg]
        L.append("  15-deg band cells (6 bands x 9 cells): pressure r = %s, RMS diff = %s MPa, "
                 "same cells in contact = %.0f%%" % ("%.3f" % cs["r"] if np.isfinite(cs["r"]) else "-",
                                                     _g(cs["rms"]), 100 * cs["agree_contact"]))
        L.append("")
    L.append("Femur cells: each model's trochlea grid is built from its own femur mesh and "
             "contact region (same rules), so femur cells are comparable but not identical "
             "patches.")
    L.append("Flexion range: %s %.1f-%.1f deg (%d frames), %s %.1f-%.1f deg (%d frames)"
             % (na, A.flex.min(), A.flex.max(), len(A.frames),
                nb, B.flex.min(), B.flex.max(), len(B.frames)))
    for M in (A, B):
        r, flip = M.patella_ml_check
        if flip:
            L.append("NOTE: %s patella medial/lateral columns were mirrored in its CSVs and were "
                     "flipped (patella-femur CoP correlation %.2f)." % (M.label, r))
    txt = "\n".join(L)
    with open(os.path.join(out_dir, "compare_%s.txt" % patient), "w") as f:
        f.write(txt + "\n")
    print(txt)

    if make_figures:
        _plot_curves(curves, patient, names, side,
                     os.path.join(out_dir, "compare_curves_%s.png" % patient))
        _plot_bands(A, B, patient, names, os.path.join(out_dir, "compare_bands_%s.png" % patient))
    print("  comparison -> %s" % out_dir)
    return summary


def _plot_curves(curves, patient, names, side, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axs = plt.subplots(len(METRICS), 2, figsize=(9.5, 2.0 * len(METRICS)), sharex=True)
    for j, reg in enumerate(("patella", "femur")):
        for i, (key, title, unit) in enumerate(METRICS):
            ax = axs[i, j]
            ca, cb = curves[reg, key]
            ax.plot(GRID, ca, color=COL_A, lw=2.0, label=names[0])
            ax.plot(GRID, cb, color=COL_B, lw=1.4, label=names[1])
            ax.set_title("%s - %s" % (reg.capitalize(), title), fontsize=8.5, loc="left")
            ax.set_ylabel(unit, fontsize=8)
            ax.tick_params(labelsize=7.5)
            ax.grid(alpha=0.3, lw=0.5)
            for x in range(15, 90, 15):
                ax.axvline(x, color="#cccccc", lw=0.5, zorder=0)
            if key.startswith("cop"):
                ax.set_ylim(0, 1)
    for ax in axs[-1]:
        ax.set_xlabel("Flexion (deg)", fontsize=8)
        ax.set_xlim(0, 90)
    axs[0, 0].legend(fontsize=8, frameon=False)
    fig.suptitle("%s (knee %s): %s vs %s model" % (patient, side, names[0], names[1]), fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.98))
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _plot_bands(A, B, patient, names, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    keys = [("force", "Force (N)"), ("area", "Area (mm2)"), ("mean_press", "Mean pressure (MPa)"),
            ("p95", "p95 (MPa)")]
    fig, axs = plt.subplots(2, len(keys), figsize=(13, 5.6))
    labels = ["%d-%d" % (b["lo"], b["hi"]) for b in A.bands["patella"]]
    x = np.arange(len(labels))
    for i, reg in enumerate(("patella", "femur")):
        for j, (k, t) in enumerate(keys):
            ax = axs[i, j]
            ax.bar(x - 0.2, [b[k] for b in A.bands[reg]], 0.4, color=COL_A, label=names[0])
            ax.bar(x + 0.2, [b[k] for b in B.bands[reg]], 0.4, color=COL_B, label=names[1])
            ax.set_xticks(x)
            ax.set_xticklabels(labels, fontsize=7.5)
            ax.tick_params(axis="y", labelsize=7.5)
            ax.set_title("%s - %s" % (reg.capitalize(), t), fontsize=9, loc="left")
            ax.grid(axis="y", alpha=0.3, lw=0.5)
    axs[0, 0].legend(fontsize=8, frameon=False)
    fig.suptitle("%s: 15-degree bands, %s vs %s" % (patient, names[0], names[1]), fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    fig.savefig(path, dpi=150)
    plt.close(fig)
