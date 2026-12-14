# V0.3 independent holdout round 2 — FAIL

Frozen detector: 7ab808ce0bf4940d18107165a7d04effad2686db.
15 compound figures, 52 manually annotated subpanels, six DOI groups, three publishers
(Springer Nature, MDPI, PLOS), all new relative to the prior development corpora.
Sources are CC BY 4.0 articles. Original PMC-hosted figure JPEGs and exact source
caption text (whitespace normalized; figure heading prefixed when separate) are
used, rather than PDF parent crops. This isolates V0.3 but is not a PDF end-to-end
test or a native-vector/high-resolution test. Source article URL, figure URL,
image size and SHA-256, and source HTML hash are in inputs.json. Original images,
HTML, manual annotation overlays and review grids remain in Box:
 /workspace/figure-development/blind-v03-r2

## Freeze and evaluation

Single assistant reviewer manually inspected figures and annotated approximate
pixel bounds on grid previews before running detector. Gold has not been
independently user-approved. Frozen input, gold and review-coordinate annotation
hashes checked before/after inference. No detector code or thresholds changed.
The score uses the existing evaluator. Thirteen figures are human-answerable;
two are strict caption-specific negative controls (one shared A/B description
and one caption without individual panel markers). The grouped six-panel
respectively example remains answerable; it is not removed merely because the
detector does not support its grammar. Reclassifying either negative as
answerable cannot change the failure result.

Gate: zero incorrect unique candidates, >=80% correct coverage, panel IoU>=0.90,
label IoU>=0.50, exact caption match. Minimum correct figures = 11 of 13.
Actual: 0 correct, 0 incorrect, 15 abstentions, 0% correct coverage, 2/2 negative
controls abstained. Zero wrong candidates is vacuous. No IoU for accepted
proposals can be reported. Relationship gate not exercised: no frozen
independent relation triples; SEM insets are included as segmentation
complexity, not tested as verified parent/inset semantic relations.

## Diagnosis (read-only after frozen inference)

- 10/13 answerable figures failed the complete/unique label set check.
- 12/13 answerable captions failed literal grammar (only the EDS caption passed).
- All five Scientific Reports figures have punctuation-style visual labels
  such as a. and nested parentheses in the caption. Current OCR token rules
  recognize only parenthesized or bare uppercase tokens. Incidental uppercase
  plot text may be detected instead.
- MDPI XRD/TG figures have labels joined to age text; current token parser
  misses them or reads unrelated A tokens. Six-panel SEM uses grouped and
  respectively grammar plus isolated uppercase labels.
- PLOS Fig6 and Fig9 of DOI 10.1371/journal.pone.0314277 have complete OCR sets
  and one geometry layout, but caption introductory semicolon is rejected.
  Fig13 has complete labels and twenty geometry alternatives, also rejected
  by caption grammar. Fig14 fails label completeness.
- EDS four-column figure has explicit valid caption but no recovered panel
  labels. Shared/dashed frames and a stacked SEM/spectrum within each column
  complicate segmentation.
- Natural negative XRD (10.1371/journal.pone.0327351 Fig19) correctly abstained
  for lack of explicit panel-caption mapping. Grouped A/B SEM also abstained.

## Reproduce

Copy the exact original JPEGs referenced in inputs.json into the input
manifest directory. Check image hashes, use the frozen detector commit and
environment in environment.txt, then run:
```sh
python benchmarks/evaluate_v03.py predict --inputs inputs.json --output new-predictions.json
python benchmarks/evaluate_v03.py score --predictions new-predictions.json --gold gold.json --output new-score.json
```
Exit 1 expected. predictions.json.gz contains complete detector output.
SHA256SUMS verifies committed evidence. Original image/HTML files are not
redistributed. This round remains an immutable failed holdout; if used to
improve algorithms it becomes development evidence, not future independent
validation. Source selection uses multiple figures per DOI, so figure outcomes
are correlated; this is a challenge corpus, not a representative prevalence
estimate. Boundaries/label rectangles are approximate visual annotations.

## Next engineering priorities (not implemented in this round)

1. Generalize label candidate grammar: a., (a), A, a) and attached age tokens;
   use spatial/text evidence and multi-scale small-region recognition, not
   unrestricted single-letter OCR. Preserve competing label identities.
2. Replace ad-hoc caption delimiters with an explicit grammar for nested
   parentheses, introductory semicolon, grouped labels and respectively,
   distinguishing shared scopes from individually assignable clauses.
3. Decouple geometry evaluation from semantic abstention; evaluate label
   recall, candidate panel IoU and caption coverage independently, in
   addition to unchanged strict end-to-end gate.
4. Add structured region hierarchy for shared legends, table-like frames,
   SEM/EDS composite columns and nested insets; preserve abstention on
   conflicting evidence. Avoid tuning solely to these 15 figures.
5. Freeze a new DOI-disjoint holdout after repair. V0.4 remains frozen.
