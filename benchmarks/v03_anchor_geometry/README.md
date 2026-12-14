# Label-anchored geometry checkpoint (v1)

Parent: 1a99a82280771a4af3114bde2d98cd40dacbdd0a. Reuses and verifies the local Box anchor prototype, with explicit beam pruning diagnostics and source-pixel ownership audit. No OCR, caption, coordinate reading or default engine changes. Input label rectangles are supplied by the oracle for geometry-only evaluation; panel gold is never passed to the partitioner.

Algorithm: sort observed anchors along each axis (not alphabetical order for identity); consider only splits between disjoint label groups; select low-ink cut candidates in local regions; use bounded, memoized recursive XY partitions and a weak label-position consistency prior. Allows narrow/noisy gutters, variable sizes and multiple graphic components per panel. Detached shared-band proposals retain the alternative without suppression; shared semantics remain unknown. All priorities are review-only, not acceptance. Search is approximate.

| Corpus | Method | Correct priorities | Wrong priorities | Abstentions | Correct candidate available |
|---|---|---:|---:|---:|---:|
| R2 development | legacy | 9/13 | 0 | 4 | 12 |
| R2 development | anchor | 13/13 | 0 | 0 | 13 |
| R3 development | legacy | 6/10 | 1 | 3 | 7 |
| R3 development | anchor | 9/10 | 1 | 0 | 9 |
| R4 DOI-disjoint geometry holdout | legacy | 7/10 | 1 | 2 | 7 |
| R4 DOI-disjoint geometry holdout | anchor | 8/10 | 2 | 0 | 8 |

Original min-panel IoU >= .90 and shared-region intrusion criterion from layout_metrics unchanged. No end-to-end or zero-error acceptance claim. The holdout was annotated before prediction, using six previously unused DOI groups (10 figures, 34 labels, complete PMC assets, CC BY 4.0), including five-panel SEM and composite SEM/EDS. Approximate visual boundaries by a single assistant reviewer, not independently adjudicated. Geometry only; grouped captions do not disqualify geometrically answerable figures.

R3 Fig7 min IoU .876 and R4 Fig7 min IoU .896 are tight-content versus margin differences: do not change historical gold or thresholds. R4 five-panel SEM Fig9 (.774) actually crosses a narrow seam, giving lower panels upper-label fragments. R3 Fig22 also splits two substantial components at the seam despite IoU passing; inspect ownership. All selected layouts retain 100% strong-ink pixels, including designated shared hypotheses, and zero rectangular overlaps, but coverage alone does not guarantee correct attribution.

Reproduce: obtain exact original images at input source URLs and verify SHA-256. Decompress gold.json.gz to gold.json, then check frozen.sha256 in corpus directory. From repository root check detector.sha256 and run:
```
python benchmarks/evaluate_anchor_geometry.py predict CORPUS predictions.json --method anchor
python benchmarks/evaluate_anchor_geometry.py score CORPUS predictions.json score.json
```
Use --method legacy for comparison. R2 and R3 inputs/gold are unchanged historical manifests. Full prediction and score JSON files are retained in Box /workspace/figure-development/v03-anchor-verified-results; BOX_EVIDENCE.sha256 pins them. Compact score rows committed here. No source images redistributed. R4 is now development evidence after inspection, and must not be reused as fresh validation after repair. V0.4 frozen.
