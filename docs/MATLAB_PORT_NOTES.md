# ST.m → pfj/soft_tissue.py

Validated on patient 1389: tendon and VI nodes equal the MATLAB `soft_tissue_1398.inp`
within 0.0001 mm (= MATLAB's printing precision), plane points identical.

Kept exactly as ST.m (so new models are comparable with old ones); each can be changed in
`pfj_case.yaml -> soft_tissue`:

1. **VI from RF points**: `VI = RF + 10 mm AP + 10 mm up` (`vi_source: RF`, `vi_ap_shift: 10`).
2. **Muscle end of the VI covers 95 % of the picked width**: ST.m makes 21 points along the
   picked RF/VI line but uses the first 20, so the last 5 % is never used.
   `muscle_line_full_width: true` uses the full line.
3. **Patella end of the VI** is 30–70 % of the fitted width (`width_scale: 0.7`).
4. **Tibial plane points**: lowest point of one half of the cartilage + the two lowest of the
   other half. Those two are usually neighbours (1 mm apart on 1389), so the plane tilt
   depends on two almost identical points.
5. The stray node 401 at (0,0,0) that ended up in the VI part is not written.

Not ported (only used for RF/VM/VL, which the model does not use): the anterior 40 % SUPPAT
split for RF, VM/VL patella regions, all RF/VM/VL parts. The Insall-Salvati estimate is
printed in the build report.
