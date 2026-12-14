# V0.3 modular engine — development checkpoint

Base: e4c5520ce958c2d9b44c67897b270177cb82185b. The frozen legacy engine and both original blind records are unchanged. This branch uses an isolated Box worktree because concurrent edits to the shared checkout were detected. No V0.4 work.

## Architecture

- caption_compiler.py: source-spanned caption nodes, nested wrappers, individual clauses, shared groups, explicit respectively mappings with shared qualifiers. Unsupported or conflicting syntax abstains.
- panel_labels.py: bounded local multi-scale OCR, punctuation and attached marker grammar, geometry-derived padded corner probes, candidate clustering, evidence retention. panel_glyphs.py adds font-template evidence for coherent sets of isolated glyphs. Searches include distractor letters/digits, and no sequence-based missing label completion. Font hashes and scores are retained; template-only and uncorroborated local readings stay review-only.
- panel_geometry.py: independent graphical cores, dense components, gutter proposals, conservative frame suppression, labelled XY candidates, shared-band hypotheses, graphical component and composite region hierarchy. Reuses tested legacy partition primitives. Original pixels are not modified.
- panel_engine.py: bounded label identity assignment enumeration, geometric constraint evaluation, abstention on conflicting or truncated searches; caption and relationships attached by observed ID, not reading order. Every output is downstream_eligible=false.
- evaluate_v03_modular.py: unassisted predict, then separate diagnose using unchanged strict gate. The oracle geometry experiment takes gold label rectangles only after prediction and is never used in inference.

## Measured development regression (not independent validation)

Both previous holdouts have been used for development. First corpus: 5/5 correct, 0 incorrect, 13/13 caption/label matches, 2/2 supported inset relations. Second corpus: 15 figures including 13 answerable and 2 negative controls; 44 answerable panels.

| Metric | Second corpus |
|---|---:|
| Correct caption clauses with shared qualifiers | 44/44 |
| Complete correct captions | 13/13 |
| Label identities present in candidates | 36/44 |
| Label spatial matches (IoU >= .50) | 19/44 |
| Detected-label geometry candidate (all panel IoU >= .90) | 7/13 |
| Selected geometry (regardless of semantic abstention) | 5/13 |
| Gold-label oracle geometry candidate | 11/13 |
| Oracle candidate including shared-region hypotheses | 12/13 |
| Selected oracle geometry | 9/13 |
| Strict correct candidates | 2/13 |
| Strict incorrect candidates | 0 |
| Correct coverage | 15.38% |
| Strict gate | FAIL |
| Negative controls abstained | 2/2 |

An intermediate run produced a six-SEM candidate with correct identity/caption and panel geometry, but failed label rectangle IoU; template-only labels now remain review-only. A later intermediate run detected all TG labels in local windows but failed label IoU against frozen approximate rectangles. Single local-window observations without independent corroboration now remain review-only. These are general evidence guards, not changes to ground truth or thresholds; they also demoted a previously correct XRD candidate, which is a documented coverage tradeoff. No claims of independently calibrated accuracy. The original second corpus labels are approximate visual annotations, and no gold rectangles have been revised.

## Reproduction

Use original image inputs/annotations from the two previous benchmark folders, with the context-enriched first-corpus manifests in v03_repair_round1. Images remain in Box. Run from this checkout:

```sh
python benchmarks/evaluate_v03_modular.py predict --inputs /path/inputs.json --output predictions.json
python benchmarks/evaluate_v03_modular.py diagnose --inputs /path/inputs.json --predictions predictions.json --gold /path/gold.json --output diagnostics.json
```

Second-corpus exit 1 is expected; first corpus passes. Full predictions are gzip-compressed. Source, result and environment hashes are retained. Box full regression: 39/39 (including old real-paper tests). The existing strict gate remains zero incorrect candidates, >=80% correct coverage, panel IoU >=.90, label IoU >=.50 and exact caption match.

## Remaining technical work

Label identity and rectangle localization are the primary bottlenecks; local white-on-dark, dot-label and attached-token observations need independent corroboration and calibrated localization. A glyph match or identity alone does not meet the existing location gate. The remaining geometry issues include common legends, composite columns with dashed touching frames and competing irregular layouts. Composite/shared regions are hypotheses, not confirmed scientific semantics. The caption grammar is explicit and bounded, not a universal natural-language parser. A new DOI-disjoint holdout is required after repair; V0.3 is not accepted and V0.4 remains frozen.
