# V0.3 RC1 integrated review pipeline

Parent: a807047a2b7cccbefc1ca66477d97d28136e2bea. Integrates the existing
appearance-aware detector, anchor geometry and text semantic graph. The
default panel engine remains unchanged; RC1 explicitly opts into the two
experimental engines. No runtime LLM, network inference, coordinate
calibration, numerical digitization or automatic database import.

## Scope

Inputs are a local JATS XML/PMC HTML article, one local figure asset, its
explicit native figure reference and expected image SHA-256. The binding
checks the native DOM and file hash, not remote authentication of bytes.
Multiple figure assets are refused. The caller supplies no panel labels.
The output records candidate geometry, textual source spans, plot axes,
legend text/swatch/color evidence, exact document-local specimen matches,
recipe edges and pixel-level evidence hashes. Shared-region ownership,
neutral/hatched styles, and category/series identities without sufficient
evidence remain unresolved. A color group is not a traced series.
The PDF extraction tools remain separate; there is no automatic PDF-only
document-to-semantic adapter in this release.

## Results

38 existing figures (15 DOIs), no new manual annotation. All produced
structurally valid reports; exact original source and pixel evidence
reverification passed. Final replay: 31 geometric/figure-scope priorities,
105 label candidates, 99 regions, 85 literal caption subject matches,
44 axis observations, 9 matching caption/y-title/unit candidates, 13
measurement conflicts, 24 legend candidates, 17 with plot color support,
2 legend identity/style corroboration candidates, 4 exact specimen mentions,
0 x-band specimen candidates, 2 shared region candidates, 220 visual
evidence records. First replay and repeat-check summaries are retained.
Three selected reports reproduced byte-identically. These are counts,
not scientifically validated precision/recall.

Historical geometry-only replay, scoring after inference on unchanged
references: R2 11/13 correct, R3 10/10, R4 7/11. Overall 28/34 correct
(82.35%), 1 incorrect (10.3390/molecules31173132/Fig3, min IoU 0.8992995),
5 abstentions, 0 incorrect splits among four negative controls. Gate remains
failed (zero incorrect + >=80%, no threshold changes). Geometry and
scientific semantics were not independently validated together. No
new semantic gold created. 83 local tests pass, including 12 added tests;
preexisting ResourceWarning in test_rebuild remains.

## Reproduce

Run from repository root in the project's Python environment with Tesseract
installed. Use the exact local corpus directories from previous checkpoints.
Full reports: Box /workspace/figure-development/v03-rc-results/replay2.
Audit and scores are archived here; full output hashes in BOX_REPORTS.sha256.

```sh
python skills/figure-rebuilt/scripts/v03_pipeline.py article.html figure.png \
  --figure 4 --asset-reference 'literal native image src' \
  --image-sha256 '<actual input hash>' --output figure-report.json
OMP_THREAD_LIMIT=1 OPENBLAS_NUM_THREADS=1 python benchmarks/run_v03_pipeline.py \
  ../blind-v03-r2 ../blind-v03-r3-labels ../blind-v03-anchor-r4 \
  --output /path/to/new-run --workers 4
python benchmarks/score_v03_pipeline_geometry.py /path/to/new-run \
  ../blind-v03-r2 ../blind-v03-r3-labels ../blind-v03-anchor-r4 \
  --output /path/to/new-score.json
```

The scoring stage opens historical references only after predictions exist.
It does not run the strict full V0.3 scientific acceptance gate or alter its
thresholds. Reports are always review_required/downstream_eligible=false.

## Remaining blockers

Incomplete legend recovery and identity coverage, black/white/hatch and
marker/line-type disambiguation, shared legend ownership, unrecognized
axis titles and unsupported layouts, caption/geometry disagreement,
specimen/age/series assignment, PDF-only adaptation, and independent
scientific validation. The present prototype records exact title and legend
evidence but does not trace curves or uniquely assign every plotted series.
V0.4 remains frozen.
