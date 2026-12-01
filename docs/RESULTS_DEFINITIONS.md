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
* **Femur trochlea**: the anterior femoral cartilage from its proximal edge down to the top
  of the intercondylar notch. Below the notch top the cartilage splits into the two condyles,
  which are not part of the grid; they are drawn in grey.
  * The angle θ is measured around the femur medio-lateral axis (centre = circle fit of the
    patellofemoral contact path). The notch is where the cartilage is split by a gap > 4 mm
    in its central part, starting in the distal femur (θ < −60°). Its top is where that split
    ends going upwards. Gaps higher up (a patchy proximal cartilage edge, holes) are ignored.
    If the notch is not visible in the cartilage (some segmentations cover it), the trochlea
    goes down to the lowest patella contact. Only the piece of cartilage connected to the
    patellofemoral contact is kept.
  * Rows = thirds of θ over the trochlea, so the row lines follow the curvature of the
    trochlea. Columns = thirds of the medio-lateral width of the trochlea's main body (its
    upper two thirds), so a narrow tongue of cartilage at the notch level does not shift the
    columns.
  * Femur totals (force, area, mean/p95/max pressure, CoP) still use all femoral contact
    with the patella (within 5 mm of the patella patch, `results: pf_cutoff_mm`), so they
    stay comparable with the patella. Band area = sum of the mean cell areas, plus the mean
    area of any contact outside the trochlea, so it is the same quantity as the patella band
    area. Checked on 16 patients: femoral and patellar band areas agree. Cells and row/column shares use only the trochlea, and
    `grid_force_frac` (frames and bands tables) is the share of the force on the trochlea.
    When the patella reaches the condyles at deep flexion, it drops below 1.
  * This grid is defined here (the earlier one was not saved), so femur cell values differ
    from the old decks; the patella values are the same.
* **Drawing**: cell colours and grid lines are drawn from smooth grid coordinates. The
  patella lines are exactly straight, and the trochlea row lines are smooth curves. Outlines
  are smoothed. The numbers come from the facets: a facet belongs to the cell that contains
  its centre.

Layout: patella book view, medial on the left; femur from the front, medial on the right,
GIF view tilted 0.8 × flexion (rounded to 5°), windows 0° (0–45°) and 55° (45–90°); left knees
are automatically shown in the right-knee layout. Colour scale per knee (shared by its variants).

Correction vs the old decks: the 75–90° p95 used frames up to ~100° while force and area
stopped at 90°; now all 75–90° values use the same frames (P01: p95 1.61 → 1.71 MPa).
