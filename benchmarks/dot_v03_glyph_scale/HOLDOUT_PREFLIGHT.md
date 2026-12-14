# V0.3 holdout isolation preflight

Use this before the next acceptance run. It is an additional check, not a change
to the panel acceptance thresholds or a way to declare independence. Freeze the
complete exposure list and the new input manifest before predictions. A known
paper remains in the exposure list regardless of its prior label (development,
failed holdout, archived or superseded). A new crop of an exposed paper is not
a new test paper. Figures from the same new DOI may appear together.

```sh
python benchmarks/check_v03_holdout_isolation.py \
  --candidate "$NEXT/inputs.json" \
  --seen "$BASE/blind-v03/inputs.json" \
  --seen "$BASE/blind-v03-r2/inputs.json" \
  --seen "$BASE/blind-v03-r3-labels/inputs.json" \
  --seen-doi 10.1371/journal.pone.0347081
```

Add other development manifests, archived drafts, and exposed DOIs from **all**
branches before use. This example is not an exhaustive exposure list. Keep the
JSON report with the benchmark run. Exit 1 reports overlapping normalized DOI
or exact image/PDF hashes; invalid input also fails. A passing report only means
there is no overlap with the supplied history. The check cannot catch different
encodings or crops of assets with missing/wrong identifiers, nor papers omitted
from the history. Older JPEG-only manifests can lack PDF hashes; counts make that
limitation visible. Keep independent reference annotations separate and continue
to enforce the original [protocol](../V03_PROTOCOL.md).

## Cross-branch check, 2026-12-14

- Archived R3 (11 figures, 5 DOIs) has no overlaps against R1, R2 and the known
  PLOS development DOI above. Adding the already-used R3 manifest to the
  exposure set rejects those same 5 DOIs and 11 figure hashes, as required.
- [Original R3 strict test](https://github.com/ZP3000/Figure-rebuilt/commit/34ff7591be373ca71fc34931689e0feda4301297):
  modular baseline 3/10 correct, 2 incorrect; experimental scale-aware arm
  0/10 correct, 0 incorrect, with all 11 figures abstained. Neither passed.
- [Appearance-aware prototype](https://github.com/ZP3000/Figure-rebuilt/commit/1a99a82280771a4af3114bde2d98cd40dacbdd0a):
  35/35 label priorities matched after developing on known R3 failures, all
  review-only. This motivates testing appearance cues on a fresh test set but
  does not validate end-to-end pairing. R3 stays excluded from the next blind
  test. No default detector changes, no gate relaxation, no V0.4 promotion.
