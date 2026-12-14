# V0.3 modular refactor round 1 — development checkpoint, not acceptance

Base commit e4c5520ce958c2d9b44c67897b270177cb82185b. The frozen old
panel_layout.py is byte-for-byte unchanged. New opt-in entry point:
skills/figure-rebuilt/scripts/panel_engine.py. No LLM or remote inference.
During this work, panel_geometry.py, panel_engine.py, panel_glyphs.py and
evaluate_v03_modular.py were discovered as untracked changes in the shared Box
worktree; their origin was not independently established. They were inspected,
integrated and tested rather than overwritten. Do not interpret their presence
as independent verification.

## Modules

- caption_compiler.py: literal legacy grammar plus scoped prefix, nested
  wrapper, introductory semicolon, and restricted explicit respectively
  groups. Shared scope, label marker and value source spans are distinct.
  Ambiguous grouped labels remain unresolved.
- panel_labels.py: token grammar, multi-scale/multi-layout OCR, local
  geometry-conditioned OCR, candidate clustering; bare-letter/marked-label
  conflicts remain visible.
- panel_glyphs.py: offline local font template comparisons for isolated
  uppercase glyph groups, competing identities and font hashes recorded.
- panel_geometry.py: independent connected components, gutters, typed region
  hierarchy, frame and shared-band hypotheses; geometry does not read gold.
- panel_engine.py: bounded identity assignments and geometric feasibility.
  No forced reading order; incomplete or conflicting assignment abstains.
- evaluate_v03_modular.py: strict score unchanged, separate caption scope,
  identity recall, spatial label recall and geometric candidate metrics.
  Gold label boxes are supplied to an isolated geometry diagnostic only
  after unassisted prediction; oracle results never count as detector success.

## Results

Earlier 5-figure development corpus: 5/5 correct, zero incorrect, both
inset-parent relationships pass the supported gate, no regression detected.
Second-round 15-figure corpus is NOW a development set, not a holdout.
13 answerable figures, 44 answerable panels; two negative controls.

- Caption full match: 13/13 figures, 44/44 panels (including group scope).
- Label candidate identity present: 37/44. Spatial label IoU>=0.50: 17/44.
  There are 53 retained label candidates, of which 17 spatially match gold.
- Detected geometry: 7/13 have an all-panels IoU>=0.90 candidate; 5/13 selected.
- Isolated geometry with human label boxes: 11/13 have a qualifying candidate,
  12/13 when shared-region hypotheses are included, 9/13 selected.
- Strict end-to-end: 2 correct, 2 incorrect, 11 abstentions, coverage 15.38%.
  Both negative controls abstained. Two incorrect proposals (Scientific
  Reports Fig8 and Molecules Fig10) match caption identities and all panel
  boundaries but fail label bounding-box IoU. This remains a strict failure;
  no gold annotation or threshold was changed to rescue the result.
- Earlier intermediate trial also falsely identified a SEM point A as panel
  a (PLOS Fig14); a mixed-label-style guard now abstains for that example.
  This heuristic is provisional and may reject legitimate mixed styles.
- Box full regression suite: 33/33 passed, including real-paper tests for
  the legacy path. New modular path also separately evaluated on both corpora.

Both historical frozen corpora remain unchanged. Original round2 input,
gold and manual annotation hashes verified. Predictions and diagnostics
are archived here. No images redistributed. Approximate manual gold from a
single assistant reviewer remains a limitation. Glyph templates depend on
local installed fonts; hashes are recorded in prediction records.

## Reproduction

```sh
python benchmarks/evaluate_v03_modular.py predict --inputs /path/inputs.json --output /path/new-predictions.json
python benchmarks/evaluate_v03_modular.py diagnose --inputs /path/inputs.json --predictions /path/new-predictions.json --gold /path/gold.json --output /path/new-diagnostics.json
```

The second command exits nonzero when the unchanged strict gate fails.
Use round1 enriched context inputs and gold for the earlier regression.
All candidates retain downstream_eligible=false.

## Next priorities

Spatial label localization is now the main bottleneck: 17/44 matches,
versus 44/44 caption matches on this development set. Improve native PDF
word/character boxes and original high-resolution crops before relying on
small JPEG labels; add resolution-aware local recognition and independent
glyph-localization tests. Preserve true label glyph rectangles separately
from OCR support/padding boxes. Improve shared legend and composite region
constraints. Keep old engine and new path separate until a fresh DOI-disjoint
holdout passes. V0.4 remains frozen. No acceptance claim.
