# Local seam repair — development regression

Parent ef163283 preserves the actual R4 holdout and its failure. This checkpoint inspected R4 outcomes; all R2/R3/R4 results below are development evidence. No new independent acceptance claim.

In R4 five-panel SEM, a narrow gutter crosses the upper row's detached labels, assigning fragments to the lower row. An edge-aware candidate rewards an abrupt occupancy transition next to a dense tile, only in a narrow low-ink interval. Unconditional edge preference fixes the SEM but regresses one previously correct XRD figure (R3 Fig3: .923 to .807). Therefore retain baseline by default. Only when a selected baseline crosses a substantial strong-ink connected component attempt the alternative. Prefer the repair if its split component identity set is a strict subset of the original, no additional strong or non-isolated raw ink is unassigned, rectangular overlap does not increase, and the shared-region hypothesis remains unchanged. A single isolated faint pixel was additionally outside the chosen R4 crop, explicitly reported. Pixel minority count alone is not semantic truth because a connected component may join two touching panels and their label ink. Both alternative layouts remain in evidence. All outputs review_required/downstream_eligible=false.

| Corpus | Legacy correct | Anchor v1 correct | Edge unconditional correct | Conditional repair correct |
|---|---:|---:|---:|---:|
| R2 (13) | 9 | 13 | 13 | 13 |
| R3 (10) | 6 | 9 | 8 | 9 |
| R4 (10) | 7 | 8 | 9 | 9 |
| Total (33) | 22 | 30 | 30 | 31 |

Conditional R4 Fig9 min IoU .9386 versus .7735; split substantial components 4 to 2. Two connected-component seam risks remain (R3 Fig22 and R4 Fig9); no evidence that their remaining minor fragments are scientifically safe, so review. The two remaining min-IoU failures R3 Fig7 (.876) and R4 Fig7 (.896) are differences between tight and margin-inclusive boxes: for each of the four panels no strong ink in its gold box is outside its predicted crop. No gold or threshold change. Strong ink coverage 100% for selected layouts (including separate shared regions); zero overlaps. This is pixel coverage, not proof of semantics.

Use `panel_anchor_partition.py IMAGE --labels LABELS.json --output OUT.json --edge-repair` for a standalone review-only interface. Labels are observed IDs and source-pixel boxes. `evaluate_anchor_geometry.py predict CORPUS PRED --method anchor-repair` followed by score reproduces the regression. Frozen R4 v1 source hashes must be checked at parent ef163283, not this revised commit. Full Box evidence and hashes in BOX_EVIDENCE.sha256. Ten new anchor tests, full 60/60 Box regression including original real-corpus tests. Existing test_rebuild unclosed-file ResourceWarning remains. No new libraries, no external model or vendored code. Default legacy/scale-aware end-to-end engines unchanged. V0.4 frozen. See docs/SCIENTIFIC_SEMANTIC_ASSOCIATION_PLAN.md for the next stage.
