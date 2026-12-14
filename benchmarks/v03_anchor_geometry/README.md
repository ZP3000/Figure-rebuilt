# V0.3 anchor-guided geometry — development checkpoint

Parent: 1a99a82280771a4af3114bde2d98cd40dacbdd0a. No changes to default baseline geometry, label engine or strict evaluator. New opt-in panel_engine --geometry-strategy anchor and independent panel_anchor_partition.py. All new outputs remain review-only. No V0.4.

## Method
Label positions are fixed identities, never inferred by reading order. Row/column alignment supplies local cut intervals and grid hypotheses. Sparse-ink gutters and pixel continuity rank local cuts; long thin plot strokes block destructive cuts. Bounded grid proposals and alternative beam search handle unequal/ragged arrangements, including 9–12 panels. Shape evidence penalizes tiny label-only strips. Detached common bands remain unknown shared regions; disconnected tiny boundary fragments are retained as unresolved evidence. A 1% panel-relative padding on each edge is constrained to its cell; content and crop boxes are separate. A large extent unsupported by a substantial graphic body triggers review instead of promoting a layout. No external code copied; implementation uses existing Python/OpenCV/NumPy/Pillow primitives. Thresholds and guards selected during development; not independently calibrated.

## Results
All comparisons use identical human anchor windows (geometry-only). R2/R3 previous oracle selected 9/13 and 6/10 respectively. Final development replay: R2 13/13, R3 10/10, zero wrong priorities; with no safe padding, earlier iteration was 22/23. All selected crop rectangles cover their anchors/content, are in bounds and pairwise nonoverlapping.

R4: 12 complete original PMC assets, 4 new DOI groups (all MDPI CC BY 4.0), 11 answerable, 41 panels and one same-axis two-curve negative. Manual visual reference rectangles and source image hashes frozen before predictions. Single assistant reviewer, not independently adjudicated. One publisher and small challenge corpus, not representative. Exact source files and raw candidate outputs in Box.

| R4 metric | Legacy | Frozen initial anchor (independent) | Final anchor (development replay) |
|---|---:|---:|---:|
| correct review priorities | 6/11 | 6/11 | 9/11 |
| incorrect positive priorities | 0 | 2 | 0 |
| answerable abstentions | 5 | 3 | 2 |
| candidate coverage | 6/11 | 8/11 | 10/11 |
| same-axis negative incorrect split | 0 | 1 | 0 |

Initial independent anchor failed. R4 repairs address narrow label-only crops, search budget exhaustion and shared-axis miscuts. The final 81.8% is development-only; the R4 gold was not altered. Unresolved: Molecules Fig2 ragged XRD (correct candidate min IoU 0.972, but risk of transferring x-axis title/stray ink; no priority), Materials Fig12 colored shared background/10 composite cells (no safe candidate). No claim that IoU alone proves complete content or semantic association. Final R4 separate scoring checks disjointness and anchor coverage. 57 Box tests pass (7 new); pre-existing ResourceWarning from test_rebuild. Strict V0.3 is NOT accepted. Next fresh DOI-disjoint geometry and full unassisted holdout needed.

## Reproducibility
Box: /workspace/figure-development/blind-v03-anchor-r4 (raw original frozen R4 assets/predictions); /workspace/figure-development/v03-anchor-results (development outputs). inputs.json, gold.json, manual_geometry_review.json, freeze.py, frozen.sha256 preserve pre-prediction annotations. Frozen original detector is frozen_r4_partition.py (SHA as frozen_detector.sha256's original path); to replay initial R4 copy it to panel_anchor_partition.py in an isolated checkout of the parent, never overwrite the active detector. Copy evaluator into that checkout. current_detector.sha256 identifies repaired source. Use reacquire.py inputs.json to obtain exact assets, then:

```sh
python benchmarks/evaluate_v03_anchor.py predict <corpus>/inputs.json <new-predictions.json> --algorithm anchor
python benchmarks/evaluate_v03_anchor.py score <new-predictions.json> <corpus>/gold.json <new-score.json>
```

Use --algorithm legacy for baseline. Gold read only at score stage. Hash inventories link compact committed scoring tables to full raw evidence in Box. The strict unassisted V0.3 benchmark is unchanged. See docs/SCIENTIFIC_SEMANTIC_ASSOCIATION.md for proposed next stage.
