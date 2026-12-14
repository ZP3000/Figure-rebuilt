# V0.3-S Scientific semantic association plan

## Goal and boundary

Convert a reviewed parent figure / panel / region into a provenance-backed scientific association, not just a text label. Keep geometry, semantic association and numerical digitization as separate stages. V0.4 coordinate extraction remains frozen. No runtime LLM, remote inference or paid API. Classical parsing, native PDF text, local OCR, deterministic constraints and human review are permitted.

A wrong semantic link is more harmful than a missing link. Never infer a sample from alphabetical order, assign a panel by proximity alone, or treat a numerical annotation/prediction as a measured result. No downstream scientific export from unreviewed geometry. All claims distinguish literal evidence, normalized representation, inference and unresolved alternatives.

## P0 — Evidence contract and scope

Define immutable identifiers: document_id (DOI + PDF SHA-256), figure_id (number/page + parent crop), panel_id (observed marker + source bounding box), region_id, text_span_id, sample_id scoped to article, relation_id. Coordinate frame is source pixel or PDF point with explicit transform. Retain caption original text and spans, local OCR word/glyph/search boxes, page body sentence and table-cell references, provenance hashes, algorithm version and review status.

Model typed regions (panel, plot, micrograph, spectrum, table, legend, inset, shared region). A panel can own multiple regions; a shared legend can apply to multiple panels. A label identity is not a sample identity. Schema should allow multiple evidence assertions and conflicting alternatives; no silent overwrite.

Implement JSON schema and SQLite tables for entities, spans, relations, assertions and review decisions. Reject invalid IDs, scope leakage, unresolved references and missing source spans. Include exact text, source page/figure, coordinate system, observed/inferred status and normalization method.

## P0 — Caption compiler and scope binding

Extend the existing caption AST, not replace it with free-form inference. Parse individual clauses, leading/trailing shared qualifiers, group labels (a,b), ranges (a–c), respectively lists, postposed labels and figure notes. Distinguish grammatical groups from unique mapping. Repair obvious punctuation only when unambiguous, preserve original text and transformation; otherwise abstain.

Prioritize the already observed R3 failure: a common nomenclature note must not be attached to panel b. Keep shared sample/curing context distinct from panel-specific content. Test nested brackets, duplicate/reordered IDs, common descriptors, mixed units and contradictory clauses. Require cardinality and scope checks before one-to-one mapping.

## P1 — Scientific meaning and sample linkage

Start with cementitious measurements rather than every scientific domain:
- measurement type: compressive/flexural strength, relative change, setting time, heat flow, cumulative heat, XRD, FTIR, TG/DTG, SEM/EDS, MIP;
- physical quantity and unit, measured versus predicted, absolute versus relative, mass versus volume basis;
- experimental conditions: sample ID, formulation/series, curing age, curing environment, temperature, treatment, specimen type;
- panel-level qualifiers and series-level qualifiers kept distinct.

Use caption/body references, table-defined sample aliases, axis titles and legend OCR evidence. Normalize units/ages only when an explicit source supports it. E.g. “28 d” in panel a may be a condition, a legend series or an x-axis value; do not propagate it to all measurements. Link sample identifiers within the article; do not equate the same identifier across papers. A table of formulations can be referenced, not reconstructed from sample naming guesses. Use exact alias matches before weaker candidates; ambiguous aliases remain review.

## P1 — Relation graph and scientific constraints

Relations: figure_contains_panel; panel_contains_region; caption_describes_panel; region_depicts_measurement; legend_applies_to_panel; series_represents_sample; observation_has_condition; sample_defined_by_table_row; inset_magnifies_region; EDS_measured_at_point; EDS_spectrum_of_sample. Separate spatial containment from scientific association. Inset or EDS measurement point requires explicit marker/caption/body evidence; proximity or reading order alone is insufficient.

Example: Fig. 3(a) compressive strength (MPa), Fig. 3(b) relative change (%). If common legend sample F10 and 28 d appear, bind separately to the panel and correct series/age, not to the nearest label. If figure says “relative change”, never enter MPa strength. Example: Fig. 9(c) is magnification of A in Fig. 9(a); preserve body sentence and visible point A evidence, distinguish c from a sample identifier. For shared region use one ID linked to multiple owners, not duplicated as independent observations.

Constraint solver resolves only when source scopes, label identities, measurement type, aliases and conditions are compatible. Maintain per-relation evidence and competing hypotheses. Missing source/contradiction => review_required. Scientific acceptance is independent from geometry priority. No data points extracted or exported yet.

## P2 — Evaluation and acceptance

Build separate modules: caption semantic binding, sample alias resolution, condition/unit extraction, shared-region ownership, inset/EDS association, evidence completeness and end-to-end relation graph. First use known R1–R4 figures and intentionally wrong pairings as regression; do not count them as new validation. Build DOI-disjoint, independently annotated holdout (at least 20–30 figures across ≥8 DOI groups and multiple publishers; expand after pilot), with positive and natural ambiguous/negative controls. Include strength vs relative strength, multiple curing ages, same code different articles, shared legends, grouped captions, predicted vs measured, SEM–EDS, ambiguous insets.

Metrics: exact typed-edge precision/recall, correct complete figure coverage, false-link count, abstention, source-span/region integrity. Keep the original V0.3 figure-level gate: zero incorrect pairing, >=80% correct coverage of answerable examples, panel IoU >=.90, label IoU >=.50; report semantics conditional on verified geometry and full end-to-end separately. For scientific semantic links, require zero wrong high-risk relations (sample, quantity/unit, age, measured/predicted), >=80% complete coverage as the initial additional gate, and every promoted claim traceable to exact source. Unknowns count against coverage; cannot lower denominator to suit algorithm. Verify that perturbing geometry and swapping labels or sample names cannot silently alter a verified link. Record failures by layer.

## Execution order

1. Freeze anchor geometry review API and original thresholds; resolve residual geometry and annotation concerns with fresh independent samples. Keep source/crop rectangles and cut audit.
2. Implement evidence schema, caption shared scopes, and deterministic source-span resolver. Unit tests then known failures.
3. Implement measurement/condition/sample dictionary and alias/table binding with conflict checks.
4. Implement shared legend, SEM/EDS/inset relation graph, preserve unresolved alternatives.
5. Freeze independent semantic and full end-to-end benchmark. Only after both geometry and semantic gates pass may the project consider V0.4 coordinate reading.

Do not overbuild a general-purpose ontology or knowledge graph first. Start from a single traceable scientific measurement association, expand based on concrete failure modes. Store compact results in GitHub and full original evidence in Box. No main merge without explicit authorization.
