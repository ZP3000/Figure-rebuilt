# Scientific semantic association — proposed development plan

## Objective and scope

Map a verified figure/panel/series to what was measured, the specimen and its experimental conditions, with an inspectable chain of evidence. A visually accurate crop is not sufficient. A 28 d compressive strength result must not be attached to a 7 d specimen, a flexural measurement, a normalized strength ratio or a predicted value. This plan does not enable coordinate digitization (V0.4), scientific inference about phases from image texture, or automatic database insertion. Runtime must be deterministic and local; no language-model calls, generative model, or remote inference.

## Contract

Use a typed evidence graph rather than a flat caption string. Stable identifiers: document_id (DOI plus source file hash), figure_id, panel_id, series_id, sample_id (local to a paper), condition_id, evidence_id. Preserve original spellings, literal values, units, and source spans before normalization.

Nodes:
- Figure, Panel, SharedRegion, Series, Axis, LegendEntry
- Measurement (property, absolute/relative/predicted/experimental role, original and normalized unit)
- Specimen (paper-local identity), Mixture, Material, Condition (age, curing, temperature, exposure, test protocol), TestMethod
- SourceSpan (PDF page/bbox, native text offset, OCR box and original image hash, JATS XML element/ID, table cell, SI file hash)

Edges: contains, caption_describes, shares_scope, axis_measures, legend_identifies, series_represents, specimen_has_condition, aliases, defined_in_table, magnifies, measured_at_point, supports, contradicts, derived_from. Every candidate edge carries evidence_ids, method/rule version, competing alternatives, status (explicit_candidate, corroborated_candidate, review_required, rejected), reason. Geometric containment is not the same as scientific identity. Do not treat repeated OCR scales as independent evidence. Do not infer a unique match merely by ordering. No unresolved edges may silently become exported scientific facts.

## Implementation stages

| Stage | Modules / concrete output | Gate |
| --- | --- | --- |
| S0 evidence interface | semantic_schema.py, source_spans.py; validated input from panel_engine and caption_compiler; immutable source identity, separate shared regions, crop/content boxes | round-trip serialization, source hash checks, missing/conflicting identity rejected |
| S1 local caption scope | semantic_caption.py; compile common figure scope, panel-specific clauses, respectively, groups/ranges, shared notes and exceptions; distinguish specimen and quantity; preserve literal source spans | exact panel-to-property, age, specimen span match; no implicit assignment on grouped ambiguous captions |
| S2 local domain normalizer | measurement_vocab.json, condition_parser.py; property and unit lexicons, aliases, explicit ages/temperature/curing; absolute vs ratio, measured vs predicted, compressive vs flexural, XRD/TG/SEM/EDS | deterministic unit and term normalization; reject dimension conflicts; preserve unknowns and alternatives |
| S3 text and table join | document_index.py, specimen_registry.py; prioritize JATS native figure refs and table cells, PDF native text fallback, OCR only when needed; parse sample definitions and mixture identifiers into a document-local registry | exact figure/panel reference, unique sample identity backed by source; cross-document IDs never merged by spelling |
| S4 legend and series identity | series_association.py; legend text/swatch/marker candidate extraction, local geometric pairing, shared-legend scope; distinguish sample series vs age series vs simulated/reference curves; no axis values digitized | one-to-one series/legend associations only where evidence supports them; grayscale/color collision and common legends tested |
| S5 cross-evidence constraints | semantic_resolver.py; enforce compatibility of panel clauses, axis title/unit, legend, table and body references; preserve incompatible alternatives; magnification and SEM/EDS point links | no incorrect high-priority scientific association on frozen unseen documents; abstain on contradictions |
| S6 evaluation and integration | evaluate_semantics.py, evidence exports to JSON/SQLite; isolated component diagnostics plus unassisted full V0.3 evaluation | separate geometric, caption, label and semantic results; retain existing strict gate; no V0.4 until explicit acceptance |

Prioritize S0-S3 before S4/S5. Early first milestone: reconstruct the semantics of compressive/flexural strength plots without numerical extraction, since these are the main risk for the all-solid-waste strength database. SEM/EDS magnification links and XRD/TG condition labels are a second milestone. Reuse existing caption_compiler.py, panel_relationships.py, PDF evidence code and geometry outputs; do not duplicate them. Use XML (JATS lxml/ElementTree) where structured references exist, regex/finite-state grammar, unit validation and bounded graph constraints. Existing graph libraries are optional; do not introduce dependencies until a measured need.

## Example (illustrative, not a recovered paper result)

Figure 6 caption: "(a) Compressive strength; (b) Flexural strength." Body/table define S10. Panel (a) y-axis explicitly says MPa; legend says 28 d; x-axis or other explicit source identifies S10. Store candidate links separately: property=compressive_strength, unit=MPa, specimen=S10, age=28 d; all cited to source spans. If the legend instead says "relative strength (%)", do not assign MPa. If S10 is mentioned in the body but not uniquely connected to this curve, specimen remains unresolved. Do not create a measured strength value. If a and b label curves in the same coordinate system, keep a single plot with two series instead of inventing two panels.

## Validation protocol

Build the initial development set from previously audited materials papers (strength, ratio/change, SEM/EDS, XRD/TG, shared legends, mixed ages), with explicit source-level annotation. Then freeze a DOI-disjoint set of 20–30 figures from at least 8 papers; keep natural negatives (same axes, ambiguous aliases, incomplete caption, predicted curves, shared note/legend, contradictory units). Use blinded manual reference annotation, ideally independently checked by a second reviewer. Record panel-level and series-level exact edge correctness, required-slot completeness, provenance validity, abstention and confusion matrix by relationship type. Report macro by DOI and micro by association, not only averages. Correctness requires all required identity edges and traceable evidence, not merely a correct field string. Use zero wrong priority scientific pairings and at least 80% correct coverage of answerable figures/association groups as proposed semantic gate; maintain the existing V0.3 zero-error and 80% unassisted gate, label IoU >=0.50 and panel IoU >=0.90 unchanged. No automatic acceptance of ambiguous groups. Freeze predictions before reading gold, preserve failed runs, distinguish development replay from independent evaluation. Recheck source hashes and negative controls before any promotion.

## Stop conditions

No automatic measurement import until geometry, label/caption matching and scientific identity are independently validated together. High oracle-geometry scores are not end-to-end validation. Current anchor geometry remains opt-in review-only; complex shared background and irregular title ownership are open cases. Coordinate/data reconstruction is deliberately frozen.

## Implementation checkpoint

S0–S3 text-side prototype and automatic source-integrity audit implemented.
See [checkpoint](../benchmarks/v03_semantics_s0_s3/README.md).
No new manual annotations were collected. Automated source and determinism
checks are not scientific-accuracy acceptance. Geometry remains frozen;
series identity, axis evidence and cross-evidence adjudication remain open.
