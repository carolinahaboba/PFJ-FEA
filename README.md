# PFJ-FEA

Automated pipeline for patient-specific **patellofemoral joint** finite element models
(Abaqus/Explicit squat, 0 → 90°).

It replaces the manual parts of the lab SOP:

| SOP step | Before | Now |
|---|---|---|
| Sculpt meshing | Cubit GUI tabs → PowerShell `sculpt` + `epu` | `python -m pfj sculpt <case>` (still needs the `.i` file from Cubit) |
| Re-import `.e` in Cubit, block / sideset naming, "check block 1 is bone", export | by hand | **gone**: the `.e` is read directly, bone and cartilage are told apart by volume, all surfaces are rebuilt from the mesh |
| Soft tissue (ST.m in MATLAB, folder pickers) | MATLAB | **Python port** that reproduces ST.m to 0.0001 mm; builds only the patellar tendon and VI |
| Abaqus/CAE assembly (import, rename, copy objects, sections, delete solid bone, RPs, mass/inertia, femur CSYS, plane + clearance, wires, sets, rigid bodies, contact, steps, BCs, loads, outputs) | ~1–2 h of clicking | **automatic**: `python -m pfj build <case>` writes a run-ready `Job-####.inp` |
| Run job, extraction scripts, GIF / 15° window figures, tables | by hand + Claude chats | `python -m pfj run <case>`, `python -m pfj post <case>` |
| TTO model | separate manual model | `--variants NoTTO,TTO` |

Still manual: segmentation, picking the landmark points in 3D Slicer, and (for now) the
Sculpt `.i` file.

## Install (once, on the Abaqus computer)

```
git clone https://github.com/carolinahaboba/PFJ-FEA.git
cd PFJ-FEA
pip install -r requirements.txt
```
Any Python ≥ 3.8 works (not Abaqus' Python). Check with `python --version` in a Command
Prompt. Abaqus' own Python is only used, automatically, for the result extraction.

## One patient

The case folder is the patient folder you already use (nothing in it is renamed):

```
1389 patient/
  ..._FEM-B.stl  ..._FEM-C.stl  ..._PAT-B.stl  ..._PAT-C.stl  ..._TIB-B.stl
  RF/  INFPAT/  SUPPAT/  TIBTUB/                <- Slicer .fcsv points (VM/VL not needed)
  femur_1389.inp  patella_1389.inp             <- Cubit export, or femur_1389.e / patella_1389.e
```

```
python -m pfj build "D:\PFJ PATIENTS\1389 patient"    # asks L/R once -> pfj_out\NoTTO\Job-1389.inp + qc_model.png
python -m pfj run   "D:\PFJ PATIENTS\1389 patient"    # abq2024 job=Job-1389 ...
python -m pfj post  "D:\PFJ PATIENTS\1389 patient"    # CSVs + GIF + 15° window figures -> pfj_out\results
```
`python -m pfj all <case> <case> ...` does build + run + post for several patients in a row.

`python -m pfj compare <case> --manual "<hand-built model folder>"` compares the automated model
with a hand-built model of the same knee (curves, 15° bands, differences, correlation).

**Always look at `pfj_out/qc_model.png` before running**: it shows the tendon, VI, MPFL wires,
epicondyles, femur CSYS and tibial plane on the bones.

If you want to see the model in Abaqus/CAE: `python -m pfj cae <case>` makes `model-1389.cae`.

Add `--variants NoTTO,TTO` (or `variants: [NoTTO, TTO]` in `pfj_case.yaml`) to also build,
run and analyse the TTO model. The Abaqus command is `abq2024` (change it in `pfj/config.py`
or per case in `pfj_case.yaml` under `abaqus: command:`).

**Short step-by-step: [SOP_PIPELINE.md](SOP_PIPELINE.md).**

See [docs/WORKFLOW.md](docs/WORKFLOW.md) for the new step-by-step SOP,
[docs/AUTOMATION_RULES.md](docs/AUTOMATION_RULES.md) for how every GUI click was turned into a
rule, [docs/RESULTS_DEFINITIONS.md](docs/RESULTS_DEFINITIONS.md) for the result definitions
[docs/MATLAB_PORT_NOTES.md](docs/MATLAB_PORT_NOTES.md) for ST.m details and
[docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) for known Abaqus errors and their fixes.

## Patient data

This repository is public. `.gitignore` blocks STL, fcsv, inp, cae, odb, images and every
`pfj_out/` folder, so patient data stays on the lab computers. Only
`pfj/data/template.inp` (materials + amplitudes, no patient data) is tracked.

## Layout

```
pfj/            Python package (no Abaqus needed)
  io.py           STL / fcsv / inp readers
  soft_tissue.py  ST.m port (patellar tendon + VI, tibial plane points)
  mesh.py         bone/cartilage classification, bone skin, surfaces, mass properties
  landmarks.py    side, femur CSYS, MPFL nodes, plane placement
  assemble.py     writes Job-####.inp
  pipeline.py     runs everything, QC figure, report
  results.py      tables (frames / cells / 15° bands) from the extraction CSVs
  figures.py      GIF and 15° window figures
  data/template.inp
abaqus/         scripts that run inside Abaqus Python
  inp_to_cae.py   Job inp -> .cae
  post/           result extraction (pfj_common, extract_grid_pressure, dump_pf_femur, ...)
tests/          validation against a hand-built model
```
