# SOP – PFJ FEA with the automated pipeline

All commands go in a **Command Prompt** (Start → `cmd`) on the Abaqus computer.

### What is `<case>`?
`<case>` is **not** typed literally. Every time you see `<case>` in a command, replace it
with **the path of the patient folder** (the folder that contains the STLs and the point
folders), **inside quotes** (needed because the path contains spaces).

Example – the command written in this SOP as
```
python -m pfj build <case>
```
is typed as
```
python -m pfj build "C:\AbaqusTemp\Carolina new models\control cohort\138904641170_auto"
```

To get the path without typing it: in File Explorer, **Shift + right-click** the patient
folder → **Copy as path** → right-click in the Command Prompt to paste (the quotes are
included). For another patient only the last part of the path changes.

---

## A. Once per computer

```
cd C:\AbaqusTemp
git clone https://github.com/carolinahaboba/PFJ-FEA.git
cd PFJ-FEA
python -m pip install -r requirements.txt
```
Needs Git for Windows and Python ≥ 3.8 (`python --version`).

## B. Every time you start working

```
cd C:\AbaqusTemp\PFJ-FEA
git pull
```

---

## C. One patient

### 1. Prepare the patient folder (manual)
```
<case>\
  ..._FEM-B.stl  ..._FEM-C.stl  ..._PAT-B.stl  ..._PAT-C.stl  ..._TIB-B.stl
  TIBTUB\  INFPAT\  SUPPAT\  RF\   4 points each (one .fcsv per point, from 3D Slicer)
```
VM and VL points are **not needed** (only the VI is built, from the RF points). If old
folders have them they are only used to warn if the left/right you type looks wrong.

**Points without Slicer (optional):** pick them on the segmentations instead:
```
python -m pip install pyvista          (once per computer)
python -m pfj pick <case>
```
A 3D window opens with the bones (semi-transparent) and the cartilage. There are 4 rows:

| Row | Marks |
|---|---|
| **INFPAT** | patella end of the patellar tendon |
| **TIBTUB** | tibia end of the patellar tendon |
| **SUPPAT** | patella end of the VI |
| **RF** | proximal end of the VI |

* The tendon and VI start and end **exactly** on these rows: the width is the row length,
  and the length runs from row to row.
* Each row is a straight line of 4 evenly spaced points with 3 handles. Drag an **end**
  sphere to change width or direction. Drag the **white middle** sphere to move the whole
  row. Row ends on a bone land on its surface.
* The tendon and VI are rebuilt and shown each time you release a handle.
* The rows start from an automatic proposal, placed where the `ST.m` construction starts and
  ends the tendon and VI, or from the points you saved last time.
* Your previous Slicer points, if the folders exist, are shown as small dark dots.
* Click **SAVE**. The points go to `<case>\picked_points\` (Slicer `.fcsv` format, plus an
  image `picked_points.png`). `pfj_case.yaml` is set to use them, with
  `soft_tissue: geometry: points` (the structures exactly between the rows). The Slicer
  folders are not changed.
* To edit later: run `pick` again.
* To go back to the Slicer points and the `ST.m` construction: delete the `points:` and
  `soft_tissue: geometry: points` lines in `pfj_case.yaml`.

`python -m pfj pick <case> --image` only saves a picture (`pfj_out\points_preview.png`).

The patient name used for all files is taken from the STL names (the part before
`_FEM-B`), e.g. `138904641170_FEM-B.stl` → `Job-138904641170`.

### 2. Mesh femur and patella (Sculpt)
```
python -m pfj sculpt <case>
```
→ `femur_####.e`, `patella_####.e` in the patient folder.

### 3. Build the Abaqus model
```
python -m pfj build <case>
```
Asks **LEFT or RIGHT** the first time (type `L` or `R`; saved for next time).
→ `<case>\pfj_out\NoTTO\Job-####.inp`

**Check before running:** `pfj_out\NoTTO\qc_model.png` (tendon, VI, MPFL, epicondyles,
femur axes, plane) and `build_report.txt`.
Optional, to look at it in Abaqus/CAE: `python -m pfj cae <case>`.

### 4. Run Abaqus
```
python -m pfj run <case>
```
It first asks **Number of CPUs for Abaqus [press Enter for 18]** – press Enter for 18 or type
another number (or skip the question with `--cpus 18`).
Progress: open `pfj_out\NoTTO\Job-####.sta` in Notepad.

### 5. Results
```
python -m pfj post <case>
```
→ `<case>\pfj_out\results\`
* `P-####_NoTTO_frames.gif` – animation
* `P-####_NoTTO_windows.png` – 15° windows figure
* `frames_…csv`, `cells_…csv`, `bands_…csv`, `band_cells_…csv` – tables for statistics

---

## D. TTO model (tendon insertion 10 mm anterior)

After C is done for NoTTO:
```
python -m pfj all <case> --variants TTO
python -m pfj post <case> --variants NoTTO,TTO --skip-extract
```
The first line builds, runs and extracts `Job-####_TTO` (in `pfj_out\TTO\`); the second
puts NoTTO and TTO in the same tables and on the same colour scale.

To do both from the start: `python -m pfj all <case> --variants NoTTO,TTO`
(or add `variants: [NoTTO, TTO]` to `pfj_case.yaml`).

## E. Several patients in a row
```
python -m pfj all <case1> <case2> <case3>
```
The left/right question (for each patient) and the CPU question are asked at the start,
then everything runs unattended.

## F. Old patients (only the CSVs from the extraction scripts exist)
```
python -m pfj report "NoTTO=<csv folder>" "TTO=<csv folder>\TTO" --side R --patient P01 --group Control
```

---

## G. Compare with the hand-built model of the same patient
After `run` (and ideally `post`) of the automated model:
```
python -m pfj compare <case> --manual "<folder of the hand-built model>"
```
`<folder of the hand-built model>` is the folder with the hand-built `.odb` (if there are
several `.odb` it asks which one), or a folder with its old extraction CSVs
(`peak_track.csv`, `grid_geometry.csv`, …). The `.odb` is only read. Both models go through
the same extraction and the same result definitions, femur axes and colour scale.

→ `<case>\pfj_out\compare\`
* `compare_<patient>.txt` – summary: mean values, difference, % difference, RMS difference and
  correlation r (0–90°) for force, area, mean / p95 / max pressure, CoP, and the 15° cell pressures
* `compare_curves_<patient>.png` – curves vs flexion, Manual (grey) vs Auto (orange)
* `compare_bands_<patient>.png` – 15° band bars side by side
* `compare_bands_….csv`, `compare_cells_….csv`, `compare_summary_….csv` – the numbers
* GIF and windows figure of both models on the same colour scale

To re-make the comparison without re-extracting the hand-built `.odb`: add `--skip-extract`.

**Several models at once**: give several variants. The first model, the hand-built one, is
the reference:
```
python -m pfj compare <case> --variants NoTTO,HandMatch,AutoPoints --manual "<case>\pfj_out\compare\manual_OUT"
```
→ `pfj_out\compare\NoTTO_HandMatch_AutoPoints\`. The curves and bars show all the models,
and the summary gives each model's % difference and r against the hand-built one.
A model that was built in **another patient folder** (e.g. a copy of the case made to test
picked points) is added with `--add "Name=<that folder>"`; repeat `--add` for more:
```
python -m pfj compare <case> --variants NoTTO,HandMatch --manual "<case>\pfj_out\compare\manual_OUT" --add "AutoAuto=<other folder>"
```
(`post` must have been run in that folder; its `pfj_out\NoTTO\OUT` is used.)
`AutoPoints` is a built-in variant: the landmark points are the picker's automatic proposals
(no Slicer, no editing). Build and run it with
`python -m pfj all <case> --variants AutoPoints --cpus 18`.

**Validation: the automated model with exactly the hand-built choices.** One command reads
the hand-built job and writes the variant `HandMatch` in `<case>\pfj_case.yaml`:
```
python -m pfj matchmanual <case> --manual "<hand-built folder>\Job-####.inp"
python -m pfj all <case> --variants HandMatch --cpus 18
python -m pfj compare <case> --variants HandMatch --manual "<case>\pfj_out\compare\manual_OUT"
```
`matchmanual` takes from the hand-built `.inp`:
* the exact tendon and VI nodes, including any move of the TENDON-1 / VI-1 instance;
* the patella position, if it was moved;
* the femur axes (`*Transform`);
* the exact tibial plane;
* the MPFL nodes.

It prints what was changed by hand (e.g. "VI: instance moved in CAE: translation [-5, 0, 2]"),
and it checks that the femur and patella meshes are the same. It also lists loads,
connector stiffnesses, contact stiffness and materials of the hand-built model, so you can
check them; these are the same in the template. The last line (`compare`) uses the hand-built
CSVs extracted earlier. If they don't exist yet, give the hand-built `.odb` folder instead.

---

## If something goes wrong
* **Sculpt hangs after an ERROR** – Ctrl + C (or close the window), then
  `taskkill /F /IM psculpt.exe /IM sculpt.exe /IM mpiexec.exe`
* **"Point folder … not found"** – the message lists the folders it sees; rename the folder.
* **Abaqus error "Surface …CARTILAGEART … contains complex intersections and/or
  discontinuous normals"** – the cartilage mesh has pinched spots at its rim. Run
  `python -m pfj fixsurface <case>` then `python -m pfj run <case>`. Why and what it changes:
  `docs\TROUBLESHOOTING.md`.
* **Job stops with "excessively distorted" elements, or the patella jumps at the start** –
  see which elements failed (Abaqus/Viewer, element set `ErrElem…`), then:

  | Problem | Check first (changes nothing) | Fix |
  |---|---|---|
  | 1. distorted femoral cartilage at the condyles (tibial plane) | `python -m pfj fix-condyles <case> --check-only` | `python -m pfj fix-condyles <case>` → `sculpt <case> --new-sculpt-inputs` → `build` → `run` |
  | 2. distorted patellar / trochlear cartilage | `python -m pfj fix-pfcartilage <case> --check-only` | `python -m pfj fix-pfcartilage <case>` → `sculpt <case> --new-sculpt-inputs` → `build` → `run` |
  | 3. patella inside the femur at the start | `python -m pfj fix-penetration <case> --check-only` | `python -m pfj fix-penetration <case>` → `run` |

  Why they happen and what each fix changes: `docs\TROUBLESHOOTING.md`. Fixes 1–2 smooth the
  cartilage STL (originals kept in `<case>\troubleshoot_backup\`); fix 3 moves the patella
  anteriorly (saved in `pfj_case.yaml`).
* **Other Abaqus error** – send `pfj_out\NoTTO\Job-####.msg` and `.dat`.
* Anything else – screenshot of the last lines of the Command Prompt.

Details: `README.md`, `docs\WORKFLOW.md`, `docs\RESULTS_DEFINITIONS.md`,
`docs\TROUBLESHOOTING.md`.
