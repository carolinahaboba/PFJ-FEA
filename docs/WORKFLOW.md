# PFJ FEA – automated workflow (replaces SOP pages 1–9)

All commands are run from the PFJ-FEA folder; `<case>` is the patient folder.

## 0. Inputs (manual, unchanged)
* Scans + segmentations (`*_FEM-B.stl`, `*_FEM-C.stl`, `*_PAT-B.stl`, `*_PAT-C.stl`,
  `*_TIB-B.stl`) in one folder per patient.
* 3D Slicer, T1 DUAL ECHO ONLY_W: one `.fcsv` per point in the sub-folders `TIBTUB`, `INFPAT`,
  `SUPPAT`, `RF` (4 points each). Without a `VI` folder the VI is built from the RF points
  shifted 10 mm (current practice). VM and VL points are no longer needed.

## 1. Mesh (Sculpt)
In Cubit's Sculpt panel make `femur_####.i` and `patella_####.i` (SOP step 5: cell size 0.8,
Auto Aligned, Pillow surfaces, Auto Generate Sidesets, *Export run files only*), then

```
python -m pfj sculpt "<case>"        # sculpt + epu for femur and patella
```
**Stop there**: no Cubit block/sideset commands, no export. `build` reads `femur_####.e` /
`patella_####.e` directly and sorts out bone vs cartilage itself. (An old Cubit
`femur_####.inp` export also works; if both exist the `.e` is used.)

## 2. Build
```
python -m pfj build "<case>"                       # asks LEFT or RIGHT the first time
python -m pfj build "<case>" --variants NoTTO,TTO  # also the TTO model (insertion 10 mm anterior)
```
The very first thing it does is ask the knee side (or use `--side L` / `--side R`); the answer
is saved in `<case>/pfj_case.yaml`, so it is asked once per patient.

Output per variant in `<case>/pfj_out/<variant>/`:
* `Job-####.inp` (or `Job-####_TTO.inp`) – complete model, ready to run
* `qc_model.png` – **look at it before running**: tendon, VI, MPFL, epicondyles, femur CSYS, plane
* `build_report.txt` – side, masses, COMs, inertias, CSYS, MPFL nodes, plane
* `soft_tissue_####.inp`, `plane_####.inp` – same content as the old MATLAB outputs
* `pfj_config.py`, `pfj_meta.json` – used by `post`

To always build both models for a patient, put `variants: [NoTTO, TTO]` in its `pfj_case.yaml`.

## 3. Run
```
python -m pfj run "<case>"          # abq2024 job=Job-#### cpus=8 interactive ask_delete=OFF
```

## 4. Results
```
python -m pfj post "<case>"
```
1. runs `extract_grid_pressure.py`, `dump_pf_femur.py`, `dump_pf_patella.py` (abq2024 python)
   → raw CSVs in `pfj_out/<variant>/OUT/` (as before);
2. makes `pfj_out/results/`:
   * `frames_P-####.csv` – per frame and region (patella / femur): force, area, mean pressure,
     p95, max, CoP, top-5% centre (raw and 5-frame smoothed), row and column force shares
   * `cells_P-####.csv` – per frame, region and 3×3 cell: force, area, pressure
   * `bands_P-####.csv`, `band_cells_P-####.csv` – the same for the 15° windows
   * `femur_grid_P-####.csv` – the femur trochlea grid (which facet is in which cell)
   * `P-####_<variant>_frames.gif` and `P-####_<variant>_windows.png` – the deck figures
All CSVs are long format with `patient, variant, side, region` columns, so files from
several patients can be stacked for statistics.

Older patients (only the CSVs exist):
```
python -m pfj report "NoTTO=<folder>" "TTO=<folder>/TTO" --side R --patient P01 --group Control
```

Everything at once, several patients: `python -m pfj all "<case1>" "<case2>" ...`
