# V0.3 source resolution and glyph-box audit

Baseline: 51463adce7fa1bf3da4db2b0d27bb639b6db40f9, exclusively. PR #1 is open/draft/unmerged and its results are not used. No detector, geometry, or strict scoring code changed. Previous blind inputs/gold and baseline source hashes verified.

## Dataset and methods

Six original publisher PDFs, same 15 compound figures as second development corpus (13 answerable, 44 answerable labels). PDF crops selected from the corresponding embedded-image objects; two SEM figures consist of contiguous raster strips. alignment.json records DOI, PDF page, box in PDF points, hashes, native sampling density, render DPI, and affine transform from JPEG to resized PDF. Correlation after ECC registration 0.939–0.997. All 15 passed registration checks; pixel correlation is a verification aid, not exact local geometric ground truth. The two native characters recovered inside the figure crops are whitespace, not panel labels. All figures have raster image content. PDFs and lossless renders stay in Box.

1. Unassisted JPEG uses the exact archived 51463ad predictions, verified equal to the committed gzip. Unassisted PDF uses the same label detector and caption compiler with budget=12, no gold read until after prediction is saved. Project boxes back to JPEG coordinates via inverse affine. No geometry re-evaluation or end-to-end claim.
2. Matched-window local OCR diagnostic: for each of 44 labels use identical physical region (old reference rectangle expanded by 45% per side); resize grayscale crops to 120 px high, same PSM 7/11/10 and inversion probe. Count presence of correct OCR token at confidence >=35, not selected prediction. Human location hints used; not an unassisted score. Keep every token, word box, parsed marker box and competing identity.
3. Targeted visual audit: 20 labels across five figures selected for known location/recognition difficulties. Inspect registered PDF at magnified scale, manually delineate glyph ROI, refine visible ink using dark/white/red thresholds inside ROI, verify red old and green revised rectangles against original. Include parentheses/dot, exclude age suffix, frame, background and search margin. Audit uses a single assistant reviewer, not independent gold. Original gold unchanged. Registration error, anti-alias thresholds and reviewer bias remain. Do not extrapolate targeted subsample to entire corpus.

## Results

| Metric | JPEG | PDF render |
|---|---:|---:|
| Unassisted identity candidate presence | 36/44 | 32/44 |
| Unassisted IoU >= .50 with frozen old references | 19/44 | 16/44 |
| Unassisted IoU >= .50 with tight diagnostic boxes (20-label subset) | 15/20 | 12/20 |
| Matched-window OCR correct identity present | 25/44 | 28/44 |
| Matched-window OCR IoU >= .50 vs old references | 12/44 | 13/44 |
| Matched-window OCR IoU >= .50 vs tight diagnostic boxes (20-label subset) | 6/20 | 9/20 |

Unassisted PDF gains 4 previously missing identities and loses 8; matched-window PDF gains 4 and loses 1. Changing image scale alone is insufficient. Current glyph templates have fixed pixel sizes; high-resolution SEM loses all six candidates, EDS gains two. Do not choose scale using gold.

20-label targeted audit: median IoU of old vs visible ink = 0.3007566; only 1/20 meets .50. Search window vs glyph box: 0/20 meets .50 (search area is not a glyph). For unchanged JPEG predictions, 15 identities observed, only 1 passed old box threshold but all 15 pass tight diagnostic boxes. This is a reference-definition issue, not evidence of a general 75% label pass rate. Examples: Scientific Reports Fig9 all 3 dot-labels; Molecules Fig10 six uppercase SEM labels; Materials Fig8 3 attached-age tokens. EDS reference frames partly shifted relative to actual glyphs; four identities missing on JPEG, two present on PDF. BSE Fig7 one missing label on JPEG. No adjusted strict end-to-end result is reported.

## Follow-up priorities

1. Independently reannotate all 44 labels using tight visible marker boxes, record separate word/search boxes, check inter-reviewer agreement; freeze new version of gold, keep old version and explicit delta. No score threshold changes and no retrospective blind-pass claim.
2. Use native text when visible and valid; otherwise retrieve source image at native sampling density, retain original alongside normalized detection scale. Build resolution-invariant glyph size search and local evidence localization. Evaluate small label identity and position independently. Test same source at multiple sampling scales; no label selection from sequence.
3. Geometry is unchanged; prior oracle selected 9/13, so remains next engineering gate after label repairs. New DOI-disjoint validation required after any repair; strict zero incorrect pairings and >=80% correct coverage, same IoU limits. V0.4 frozen.

## Reproduce in Box

Directory /workspace/figure-development/v03-source-comparison, alongside Figure-rebuilt-modular fixed at 51463ad and blind-v03-r2. Scripts expect these sibling directories. Download source PDFs with download.py (the source URLs are explicit); prepare.py renders/registers crops. Run local_compare.py, audit.py, score_audit.py and compare_unassisted.py with the baseline virtual environment and OMP_THREAD_LIMIT=1. The last script checks that the original archived prediction matches the local copy at ../v03-modular-release-results/r2-predictions.json; that local copy can be reconstructed by decompressing the committed gzip. Repeated unassisted run reproduced identical paired scores. All diagnostic outputs and per-label overlays remain in Box. Gzip files in this report preserve complete structured evidence; no publisher figures or PDFs redistributed.
