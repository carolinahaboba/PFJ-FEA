# Result definitions

Same definitions as the lab decks (checked on P01: every patella cell value, band force,
area and p95 of `output example.pptx` is reproduced).

| Quantity | Definition |
|---|---|
| facet pressure | mean nodal CPRESS of the facet corners; facet in contact if > 0 |
| force | Σ p·A over contacting facets (N) |
| area (frame) | Σ A of contacting facets (mm²) |
| mean pressure | force / area |
| p95 | pressure exceeded only by the hottest 5 % of the contact area |
| CoP (blue dot) | p·A-weighted centre of the contact |
| top-5 % centre (ring) | area-weighted centre of the hottest facets that make up 5 % of the area |
| smoothing | markers averaged over 5 consecutive frames (centred) |
| cell pressure (frame) | cell force / cell contact area |
| empty cell | < 0.1 MPa |
| band cell pressure | mean of the frame cell pressure over the band frames where that cell is in contact |
| band area (figures) | sum over cells of their mean contact area (as in the decks); the plain mean contact area is in the CSV as `area_mean_mm2` |
| band force | mean over all band frames |
| band mean pressure, p95 | mean over band frames with contact |
| shares | row (distal/mid/proximal) or column (medial/central/lateral) force / total force |
| bands | 0–15, 15–30, 30–45, 45–60, 60–75, 75–90° (last band includes 90°, frames above 90° are not used) |

Grids:
* **Patella**: from `extract_grid_pressure.py` (PCA frame of the articular surface, thirds of
  the proximo-distal and medio-lateral extent). Older CSVs from right knees often have the
  medial/lateral columns mirrored (the old `ML_GLOBAL` default was only right for left knees);
  the analysis detects this from the patella–femur contact movement and flips it, printing a
  note. New models get `ML_GLOBAL` from the knee side automatically.
* **Femur trochlea**: patellofemoral region = femoral facets in contact within 5 mm of the
  patella contact patch at least once (`results: pf_cutoff_mm`). Rows = thirds of the angle
  around the femur medio-lateral axis (centre = circle fit of the region, so the rows follow
  the curvature of the trochlea); columns = thirds of the medio-lateral extent.
  This grid is defined here (the earlier one was not saved), so femur cell values differ
  slightly from the old decks; the patella values are the same.

Layout: patella book view, medial on the left; femur from the front, medial on the right,
GIF view tilted 0.8 × flexion (rounded to 5°), windows 0° (0–45°) and 55° (45–90°); left knees
are automatically shown in the right-knee layout. Colour scale per knee (shared by its variants).

Correction vs the old decks: the 75–90° p95 used frames up to ~100° while force and area
stopped at 90°; now all 75–90° values use the same frames (P01: p95 1.61 → 1.71 MPa).
