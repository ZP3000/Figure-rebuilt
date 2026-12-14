# Scale-aware V0.3 integration and DOI-disjoint holdout R3

This branch adds reusable scale-aware label detection to the modular 51463ad engine, via the source-audit history. The default baseline behavior remains unchanged. The opt-in scale-aware mode is deliberately review-only; it may generate layouts but cannot promote them to strict candidates. No geometry, caption grammar, or strict acceptance thresholds changed.

## Holdout

11 complete single-image PMC figure assets from 5 new DOI groups, including 10 answerable compound figures (35 labels) and one natural negative. Two multipage figures initially considered were excluded before freezing because their separate published assets are not complete parent figures. Inputs, exact image hashes, manual panel and visible-ink label reference boxes and source-code hashes were frozen before inference. A single assistant reviewer inspected magnified glyphs before predictions; no second reviewer. This is a new DOI-disjoint holdout for the integrated version, not a PDF-crop end-to-end test, and not an independently human-adjudicated reference. Figures 3 and 22 of Scientific Reports, two Materials setting/XRD figures, four Materials SEM/XRD/strength figures, two yellow-label Polymers SEM figures and one caption-ambiguous SEM negative. Nine-panel SEM remains answerable despite the engine's eight-label geometry limit.

| Metric | Baseline | Scale-aware |
|---|---:|---:|
| Spatially correct labels in candidate pool | 27/35 | 27/35 |
| Spatially correct labels available to geometry | 27/35 | 26/35 |
| Caption clauses match | 30/35 | 30/35 |
| Selected geometry all panel IoU >= 0.90 | 4/10 | 3/10 |
| Oracle geometry correct selected | 6/10 | 6/10 |
| Strict correct / incorrect / abstention (11 figures) | 3 / 2 / 6 | 0 / 0 / 11 |

The scale-aware mode cannot pass the strict gate by design, not because every layout is wrong. Its candidate-stage metrics are the appropriate comparison. It loses one good label due to incidental a. on a SEM image at a different scale. Both methods miss six yellow labels and two white-box SEM labels. Baseline errors are Fig8 common note attached to panel b, and Fig7 panel b boundary IoU 0.876. Zero incorrect proposals by abstention is not accuracy. V0.3 remains unaccepted.

## Reproduction

From repository root, create a directory with the frozen inputs.json and decompress gold.json.gz there. Run reacquire.py on the manifest to fetch exact original images. Verify detector.sha256 from repository root and frozen.sha256 from corpus directory (the latter includes manual_review_coordinates.json). Use benchmarks/evaluate_v03_modular.py predict --inputs ... --output ... --label-strategy baseline (or scale-aware); diagnose separately after prediction. Full predictions and scoring reports are retained in Box /workspace/figure-development/blind-v03-r3-labels/archive with SHA-256 inventory; compact summary and gold committed here. No image assets redistributed. The freeze.py script documents pre-inference annotation construction; final frozen gold is authoritative. 46 local regression tests passed including seven new coordinate and conflict tests.

Further development must treat R3 as development evidence, not reuse it as a fresh holdout. Candidate additions must preserve competing observations, avoid treating correlated scales as independent proof, and keep new algorithms opt-in until independently validated. V0.4 frozen.
