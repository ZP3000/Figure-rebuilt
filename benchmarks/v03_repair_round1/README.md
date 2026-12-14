# V0.3 repair round 1 (development regression, not blind acceptance)

Baseline: blind round 1, detector b16361e; immutable results in ../v03_blind_round1.
The five figures have been used to diagnose and repair the detector and must
not be described as an independent holdout again. The source annotation boxes
are unchanged. Source PDFs and rendered figures remain in Box; this directory
contains only numeric/text evidence, manifest and reproducible results.

## Changes

1. Explicit caption clauses after a complete introductory sentence, and an
   'and' delimiter immediately before a new explicit marker. Grouped markers,
   mixed grammars, repeated markers and unsupported disjunctions still abstain.
2. Local OCR at 1x and 3x, physical duplicate clustering, complete explicit
   parenthesized labels preferred over isolated bare letters. Excluded hits
   remain in the audit record; distinct explicit duplicates remain ambiguous.
3. Candidate geometry adjudication with connected graphical cores, one intact
   core per panel, similar core dimensions, relative margin consistency and
   dominant gutter evidence. Competing layouts and diagnostics are retained.
   If structural evidence is insufficient or close, or search is truncated,
   abstain. This is a heuristic rather than a calibrated confidence probability.
4. Inset-parent relationships: literal point marker in caption, original body
   text with figure-specific region references, and optional independently
   recognized red point-marker glyphs within candidate parent panels. Ordered
   context alone stays review-only. Conflicting or missing evidence abstains.
   Current visual marker extraction supports red isolated characters only.
5. Optional separate relationship scoring gate with context SHA-256. Panel
   geometry/label/caption thresholds remain unchanged. All outputs retain
   downstream_eligible=false.

## Measured results

| Metric | Frozen baseline | Repaired development regression |
| --- | --- | --- |
| Figures correctly proposed | 0/5 | 5/5 |
| Incorrect unique panel candidates | 0 | 0 |
| Review-only/abstained figures | 5 | 0 |
| Correct coverage | 0% | 100% |
| Panels meeting original criteria | 0/13 | 13/13 |
| Mean panel IoU | n/a | 0.95849 |
| Minimum panel IoU | n/a | 0.9004 |
| Minimum label IoU | n/a | 0.5517 |
| Inset relationships with text + visual evidence | not implemented | 2/2 |
| Box full regression suite | | 30/30 |

Wang Fig.3 absolute strength vs strength rate: both caption clauses match.
Wang Fig.9: local OCR recovers all four panel labels; red marker A in a and B
in b independently corroborate the ordered body reference for c->a and d->b.
Tesseract scores 95 and 84, respectively, are not probabilities of correctness.
Explicit-text-only relationship gate is false (the original body uses an
ordered list, not 'respectively'); text+visual supported gate passes on this
development example. Relationships still require independent scientific review.
Hu Fig.5 c IoU is only 0.9004, barely above threshold; robustness not proven.

## Reproduction

Original pinned PDFs/crops in ../v03_blind_round1/inputs.json. On Box copy the
derived context inputs and gold to the original PNG directory, then run:
```sh
python benchmarks/evaluate_v03.py predict --inputs /path/inputs-repair-context.json --output /path/new-predictions.json
python benchmarks/evaluate_v03.py score --predictions /path/new-predictions.json --gold /path/gold-repair-context.json --output /path/new-score.json
FIGURE_REBUILT_CORPUS=/workspace/figure-development/corpus FIGURE_REBUILT_V03_CORPUS=/workspace/figure-development/blind-v03 python -m unittest discover -s tests -v
```
predictions.json.gz contains the full original JSON from the final repair run.
SHA256SUMS checks the committed artifacts; the original blind inputs/gold
hashes were rechecked after the run and match the frozen baseline.

## Acceptance status

Development regression passes. Formal V0.3 independent acceptance remains
blocked until a newly frozen DOI-disjoint corpus with natural ambiguous
negatives, diverse publishers, shared legends/frames and inset relations
passes. Original manual reference annotations were assistant-generated, not
independently user-approved. Thresholds and heuristics were selected during
development and may overfit the small corpus. V0.4 stays frozen. No automatic
data export. Existing warnings about pale marks, overlapping regions and
limited caption grammar remain.
