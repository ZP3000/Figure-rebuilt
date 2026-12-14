# V0.3 label source and scale follow-up — development diagnostics

Detector remains 51463adce7fa1bf3da4db2b0d27bb639b6db40f9. The previously frozen input, gold, detector sources and both development branches are unchanged. No geometry, caption or V0.4 modifications. These experiments use the same previously inspected 13 answerable figures (44 labels) and two negative controls, not a new independent test.

## Reference audit

The remaining 24 labels were visually reviewed in registered original PDF crops, using explicit human-selected glyph ROIs and ink thresholds. The previous 20 reference audits were retained. Parentheses and dot punctuation are included, attached age text and background excluded. For labels clipped at source-image boundaries, only visible ink is measurable. All 44 were annotated by the same assistant reviewer after prior results were known: diagnostic, not independently adjudicated replacement gold. The old gold remains frozen. Old versus tight-box IoU: median 0.420, 17/44 >= .50. Frozen JPEG: 36 identities present, 19/44 old box passes, 36/44 tight box passes. Native PDF: 32 identities present, 16/44 old box passes, 31/44 tight box passes.

## Experimental candidate recovery

- Fixed image widths 640 and 960, plus native PDF: retain mapped candidates from each run. No selection using gold. Union: 38/44 tight spatial matches, 8/13 complete label sets spatially.
- Dense-core-normalized glyph template matching (core widths 200/260/340): only attempt for 3–8 similar, separated dense regions with count equal to caption identities. Existing coherent template matcher, including distractor characters, unchanged. Six SEM labels recovered at 260/340; union becomes 39/44, 9/13 complete figures.
- Geometry-derived local OCR: bounded gutter/core top-left and bottom band regions, contrast and optional long-line suppression, fixed-height normalized crops; run only when candidate identities are missing, no human ROI. Union becomes 43/44 spatial matches, 12/13 complete figures. The remaining b identity is initially an incidental bare B, not the correct marker.
- Component-dot OCR: when no explicit or coherent-template evidence exists, detect adjacent dark glyph and punctuation components from geometry-derived windows, recognize as explicit dot marker; no sequence-based completion. Recovers the missing b. Candidate spatial presence 44/44.
- Conservative review-priority fusion: cluster physical locations for each identity; choose actual medoid rectangle from a uniquely supported cluster; preserve alternative observations and bare distractors, refuse competing explicit/template clusters and overlapping identities. All outputs remain review_required/downstream_eligible=false. Repeated scales from the same image are NOT independent scientific evidence.

## Results and counterchecks

44/44 labels have a correct spatial candidate; 44/44 review-priority medoid rectangles meet diagnostic tight reference IoU >= .50, 0 incorrect priority candidates. All 13 answerable figures have complete correct review-priority label sets in this development sample. Seven labels have competing spatial groups, retained. Against unchanged old references only 21/44 priority boxes pass. Median tight IoU .8894, minimum .5133. At thresholds .60/.70/.80/.90 the priority passes are 42/41/31/20. Under all 81 combinations of independent +/-1 JPEG-pixel perturbation on each reference edge, only 37/44 always pass .50. Two negative figures have no promoted label priorities (grouped SEM unresolved; missing-marker caption empty). Seven synthetic adversarial fusion tests pass; they exercise missing labels, incidental bare tokens, conflicting explicit identities, duplicate locations, cross-identity overlap and medoid preservation. Pool construction independently reproduced identical data before scoring. These tests are not an independently calibrated error rate.

## Reproduction

Box: /workspace/figure-development/v03-source-comparison. Existing source-audit scripts and artifacts live at this root; detector fixed sibling Figure-rebuilt-modular and original blind-v03-r2 are required. Place audit_remaining.py at root; remaining scripts in followup/. Use the existing baseline virtual environment. Run audit_remaining.py then followup/reference_combine.py; run followup/scale_probe.py, followup/core_scale_probe.py, followup/region_ocr_probe.py, followup/build_pool.py, followup/component_probe.py, followup/fusion_probe.py, followup/perturbation.py. Use OMP_THREAD_LIMIT=1 for OCR experiments. Run python -m unittest discover -s followup -p test_fusion_probe.py. Archived structured results are compressed without source PDFs or figure images. Full source figures and visual annotation overlays are retained in Box.

## Status

Promising candidate-discovery prototype, not integrated into production detector or strict benchmark. The diagnostic references require independent verification and a versioned annotation protocol. Development thresholds, windows and scales are not validated on independent DOI groups. Existing strict gate is unchanged (zero incorrect pairings, >=80% correct figure coverage, panel IoU >=.90, label IoU >=.50). No new end-to-end result claimed. Geometry oracle selection previously 9/13, so the full system remains unaccepted. Freeze V0.4.

The full raw evidence.tar.gz is retained in Box followup_archive/; BOX_EVIDENCE.sha256 records its digest. This repository contains scripts, diagnostic reference and compact score tables only.
