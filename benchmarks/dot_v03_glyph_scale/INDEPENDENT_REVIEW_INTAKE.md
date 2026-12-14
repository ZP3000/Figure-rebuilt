# Independent manual review intake

Make each response separately using the same frozen inputs and original-sized crops.
The response is **not** evaluator gold. Use this envelope:

```json
{"reviewer_id":"reviewer A","inputs_sha256":"<input file SHA-256>","figures":[
  {"id":"<exact input id>","image_sha256":"<frozen PNG SHA-256>","caption_sha256":"<SHA-256 of exact UTF-8 caption>",
   "answerable":false,"reason":"The caption only applies to the figure as a whole.",
   "panels":[{"label":"a","bbox_px":[5,4,200,170],"label_bbox_px":[8,7,17,20],"caption_span":null}],
   "shared_regions":[]}
]}
```

Use one response per input ID. For answerable figures, give at least two panels and an
exact, non-overlapping half-open character span into the original caption for each
label. Leave any shared introduction out of panel-specific spans. Index characters
by Unicode code point, not bytes. Ambiguous cases may have visible labels without a
caption span. Record label and panel boxes as half-open integer coordinates in the
PNG grid, and shared regions as objects with `role` and `bbox_px`. Do not infer a
caption assignment from labels, row order or plot similarity alone.

```sh
python benchmarks/check_v03_manual_reviews.py \
  --inputs reviewer-a/inputs.json --inputs-b reviewer-b/inputs.json \
  --review-a review-a.json --review-b review-b.json \
  --output disagreement-report.json
```

When given both input paths, this also verifies the images in each reviewer copy
against the identical frozen manifest. This checks hashes, answerability, span validity, bounds and discrepancies at panel
IoU 0.90 and label IoU 0.50, without changing any acceptance metric. It does not prove
reviewer independence, approve identical reviews, adjudicate conflicting evidence, or
write gold. Review discrepancies and document provenance before freezing any benchmark
reference. Predictions still cannot use the review files.
