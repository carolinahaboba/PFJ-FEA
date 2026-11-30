# Troubleshooting

## Abaqus: "CARTILAGEART … contains complex intersections and/or discontinuous normals"

### What you see
The job stops right after the start. In the Command Prompt or in `Job-####.msg`/`.dat`:
```
***ERROR: Surface ASSEMBLY_FEMUR_1_CARTILAGEART specified under *CONTACT CLEARANCE
          ASSIGNMENT or *CONTACT INITIALIZATION ASSIGNMENT in step 1 contains complex
          intersections and/or discontinuous normals.
```
(It can also name `PATELLA_1_CARTILAGEART`.) The warnings around it (`TYPE=BELOW MIN mass
scaling will be ignored…`, `facet thicknesses … reduced … VI-1`) are normal and appear in
every model. They are not the problem.

### Why it happens
`CARTILAGEART` is the articular surface of the cartilage: every outer face of the cartilage
mesh that does not touch the bone. Abaqus uses it for the **contact initialization**
(interference fit) between femur, patella and tibial plane. For that it needs a clean,
single-sheet surface, where every edge is shared by at most two faces and the normals change
smoothly from one face to the next.

Sometimes the segmented cartilage has thin or pinched spots, usually at the **rim of the
cartilage** (notch, edges of the trochlea, small islands). After meshing with Sculpt, the
surface can then have:
* **non-manifold edges**: two cartilage blocks touching only along one edge, so 4 faces
  share the edge;
* **non-manifold vertices**: two parts of the surface touching only at one node;
* **sharp folds**: one element thick cartilage at the rim, where the surface turns back on
  itself (>120° between neighbouring faces).

Abaqus cannot decide which side is "outside" there and stops. This depends on the patient's
segmentation, not on the pipeline settings. The same mesh would fail the same way in a model
built by hand in Abaqus/CAE.

### What to do
```
python -m pfj fixsurface <case>
python -m pfj run <case>
```
(add the same `--variants …` you used, e.g. `--variants NoTTO,TTO`).

`fixsurface`:
1. switches the repair on for this patient (it writes `mesh: repair_articular: true` in
   `<case>\pfj_case.yaml`, so every later `build` / `all` for this patient keeps it);
2. rebuilds the job(s). The faces at those spots are left out of the `CARTILAGEART` surface,
   repeating until the surface is clean. **Only the surface changes:** the cartilage
   elements, the mesh and everything else in the model stay the same;
3. prints how many faces were removed and where, and writes it in `build_report.txt`
   (line "articular surface repair").

Usually a handful of faces at the cartilage rim are removed, far from the patellofemoral
contact, so the results are not affected. **Check:** if many faces are removed (more than
about 1% of the articular faces), or the printed positions are in the trochlear groove /
on the patella ridge, the segmentation should be fixed there instead (smooth or thicken the
cartilage in Slicer/Geomagic, then `sculpt` + `build` again).

To switch the repair off again, delete the two lines `mesh:` / `repair_articular: true` from
`pfj_case.yaml`.

If `fixsurface` reports **0 faces removed** and the error is still there, send the femur
`.e` file and the `.msg` file to Claude.
