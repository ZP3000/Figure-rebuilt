# V0.3 — labelled panel geometry and caption association

## Status

Experimental. V0.4 is frozen. No predicted panel is automatically eligible for database export. User-approved, independent cementitious-material gold annotations are required before scientific acceptance.

## Development changes

- Recursive label-anchored geometry, explicit half-open pixel coordinates; handles one-pixel whitespace gutters, multiple rows/columns, up to eight labels, and a bounded candidate search.
- Four-sided near-edge frame suppression on a separate analysis mask, with original image preserved and suppressed rectangles reported.
- Caller-marked shared legends stay separate. A detached top band obstructing geometry may generate an alternative, review-only shared-content hypothesis; no automatic legend semantics.
- Local Tesseract candidate labels; explicit prefix/suffix caption grammar and exact source spans; never map captions by panel reading order. Grouped/duplicate/mixed ambiguous clauses, missing labels, touching regions without clean cuts, and competing layouts require review.
- Every result has downstream_eligible=false. No changes to axis detection or data digitization.

## Independent blind benchmark protocol

Keep development, validation and blind papers separate by DOI. Use only openly licensed figures. Save exact source PDF DOI, license, PDF SHA-256, page, parent figure ID, render DPI, parent crop bbox and image SHA-256. Annotate on the original lossless parent PNG, coordinates half-open [left,top,right,bottom] in pixels. Record (a), (b), ... identity, label rectangle, full panel rectangle and literal caption phrase. For common-only or ambiguous captions mark answerable=false and include reason. Do not guess a panel-specific phrase from the drawing. Record shared regions and their scope separately. Do not include panel coordinates or expected labels in the input manifest.

For independent review of a grouped caption, an optional panel field
`semantic_scope_span` may point to the exact group descriptor in the original
caption (half-open character offsets). It is separate from `caption_span`:
several panels may share the same scope span, but the scope must not overlap
any panel-specific span. Review intake reports disagreements without writing
gold. An adjudicator may carry the independently verified descriptor into
`semantic_groups` in the finalized gold; do not infer it from predictions.

Store two manifests separately. Example inputs.json (placeholder values, NOT a test result):
```json
{"figures":[{"id":"DOI/Fig3","image":"fig3.png","image_sha256":"<actual SHA256>","caption":"Figure 3. (a) compressive strength; (b) flexural strength.","doi":"<DOI>","license":"CC BY 4.0","page":6,"figure_id":"3","render_dpi":250,"parent_bbox_pt":[0,0,1,1]}]}
```
Example gold.json (all boxes and hashes must be replaced by independent manual annotations):
```json
{"inputs_sha256":"<SHA256 of frozen inputs.json>","figures":[{"id":"DOI/Fig3","image_sha256":"<actual SHA256>","caption_sha256":"<SHA256 of exact caption UTF-8>","answerable":true,"panels":[{"label":"a","label_bbox_px":[10,10,30,25],"bbox_px":[5,5,400,300],"caption_text":"compressive strength"},{"label":"b","label_bbox_px":[420,10,440,25],"bbox_px":[410,5,800,300],"caption_text":"flexural strength."}],"shared_regions":[]}]}
```

Freeze the image hashes, manifest and annotations before evaluating. Prediction consumes only inputs.json, never gold.json. The scorer rechecks the checksum of the literal caption carried by each prediction, including abstentions. Do not remove figure prefixes or normalize whitespace before hashing. Run:
```sh
python benchmarks/evaluate_v03.py predict --inputs /path/inputs.json --output /path/predictions.json
python benchmarks/evaluate_v03.py score --predictions /path/predictions.json --gold /path/gold.json --output /path/score.json
```
The second command returns failure when the gate is not met. Proposed gate: zero incorrect unique candidates, >=80% correct candidate coverage among answerable figures, each panel IoU >=0.90, each label IoU >=0.50, exact label-linked caption text match with whitespace normalization. Ambiguous gold examples must abstain. These provisional metrics do not authorize automatic scientific data export; user approval and representative independent evidence are required. Score preserves abstentions instead of hiding them. Shared legend ownership is not automatically resolved and must still be reviewed. Do not tune and retest against the blind corpus as if it remained independent.

## Development-only real example

PLOS One DOI 10.1371/journal.pone.0347081 Fig.5, CC BY, existing V0.2 development corpus. Render at 250 dpi; caller supplies A/B expected-label hint for this development experiment only. Tesseract identifies both labels; frame removed, sliver candidates rejected, one plausible left/right layout. The original caption lacks explicit A/B marker mapping, so both associations remain unresolved and the whole figure is review_required. This is not independent validation. No images are redistributed here; development JSON contains source image hash, boxes and review reasons.

## Relationship extension (repair round 1)

For a separate inset-parent acceptance gate, add the exact original body
context string, its SHA-256 (UTF-8), and provenance to the figure in inputs.json
as context, context_sha256 and context_source. Add the same context_sha256 and
independent relationships triples [child_panel, parent_panel, point_marker]
to the matching gold row. Set relationship_gate_required=true at the gold
root if the relationship gate is required. The scorer reports geometry and
relationship gates separately. Correct ordered-text-only hypotheses do not
pass the supported relationship gate: explicit text or matching text and
visual-marker evidence is required. Never treat this as authorization to
export scientific measurements without independent review.

See [repair-round development regression](v03_repair_round1/README.md).
The prior blind corpus is now a development corpus, not a new holdout.
