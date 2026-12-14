# Scientific semantics S0–S3 prototype

Parent: a504d19ab2147cb55035fb1d450114ff466dcac8. User requested skipping new manual annotations and commencing semantics development. No manual figure boxes or semantic ground truth are used by this module or its automatic audit. Existing geometry and coordinate extraction unchanged.

## Implemented

- semantic_schema.py: deterministic evidence graph, DOI + exact file hash namespace, literal source spans, typed nodes/edges, review-only export and structural validation.
- document_index.py: offline JATS XML / PMC HTML parsing with native figure IDs, source DOM paths, table cells and native figure cross-references. Supports standard HTML figure captions, PLOS heading-only captions and corroborated ACS numeric headings.
- condition_parser.py: literal property and condition lexicon, pressure/percent units, duration and temperature observations, relative quantity and predicted/measured origin cues. No unit or sample assignment solely from order.
- semantic_caption.py: uses existing caption compiler; explicit common and local scopes, trailing figure notes, restricted numeric duration and 'for' syntax repairs, suffix whitespace span repair. Multiple properties and conflicting units/origins stay review candidates. Caption markers do not imply separate graphical panels.
- specimen_registry.py: explicit mixture-table header and sample codes; expands only declared rowspan/colspan with source cell provenance, retains shared recipe names as distinct paper-local identities. Conflicting recipe rows retained for review, unsupported spans rejected.
- scientific_semantics.py: executable source-to-graph pipeline with exact DOM re-extraction and input hash verification. Native body reference attaches only to figure; literal caption specimen mentions are not series identities. All outputs downstream_eligible=false. No numerical digitization, auto database import, model inference, or network access. lxml added as explicit dependency (already present in Box environment).

## Automatic audit (not accuracy benchmark)

26 existing local HTML files considered, 25 valid unique DOI documents, one previously saved reCAPTCHA HTML excluded with explicit error (no bypass attempted). Final iteration: 362 figures indexed, zero recognized figure elements skipped; 133 figures with caption marker candidates, 94 with literal labelled-subject parses, 39 unresolved. 293 labelled subjects, 269 figure/subject records with property candidates, 51 figure/subject records with specimen mentions, 61 document-local specimen codes, five unsupported mixture tables. 1967 nodes, 1947 edges, 2933 evidence spans. Exact source locator verification and identical deterministic graph replay passed for all 25 valid sources. Caption parse counts are coverage proxies, not correct association rates.

Known real-source regressions:
- 10.1038/s41598-018-34851-4: Fig4 separates flexural/compressive properties and sample-name mentions, Fig5 preserves ratio and comparison durations, Fig7 preserves SEM specimen and hydration-age observations. Nine mixture-table sample codes.
- 10.3390/ma16114137: Fig3 separates XRD and activity; Fig7 separates shorthand compressive/flexural. Table3's A3 (B3, C3) yields distinct specimen codes sharing the literal recipe row. Thirteen codes.
- 10.3390/ma18102388: Table2's hierarchical headers and explicit row spans yield ten recipe codes; Fig8 note remains figure-level rather than attached to fluidity.
- Relative response versus mixture-ratio predictor regression is tested. A strength property without explicit unit remains unspecified, not automatically MPa.

Audit history preserves earlier parsing failures and subsequent fixes. All 71 local tests passed (14 new, synthetic fixtures + adversarial invariants). Pre-existing test_rebuild ResourceWarning remains. No new independent semantic truth, no claim of zero scientific errors or 80% acceptance.

## Run

From repo root:
```sh
python skills/figure-rebuilt/scripts/scientific_semantics.py article.html --figure 4 --output graph.json
python benchmarks/audit_semantic_sources.py /path/to/sources/*.html --output new-audit
```
JATS .xml and .nxml also supported. DOI verified against embedded metadata. Output files are created exclusively; audit returns nonzero on source errors but preserves all successful graph outputs and error rows.

Full raw graphs and iteration logs in Box /workspace/figure-development/semantic-s0-s3-results. Source files in existing blind-v03-r2/sources, blind-v03-r3-labels/sources, blind-v03-anchor-r4/sources. Commit only compact aggregate/hash reports and synthetic tests, not full article text. detector.sha256 tracks current code. BOX_GRAPH_EVIDENCE.sha256 inventories full final outputs.

## Remaining work

S0–S3 is a first text-side prototype, not completed semantic module. PDF-only source adapter, cross-file SI association, geometry/axis evidence integration, explicit body-panel linking, complex caption grammar, full condition scoping, unit conversion and material role/basis normalization remain incomplete. Table aliases are shared recipe relationships, not equivalence of experimental specimens. S4: legend swatches, grayscale/line/marker discrimination and series association; S5: evidence conflict resolution across axis, caption, legend, table and body; S6: accuracy evaluation, only when reference truth is available. No change to strict V0.3 gate, V0.4 frozen.
