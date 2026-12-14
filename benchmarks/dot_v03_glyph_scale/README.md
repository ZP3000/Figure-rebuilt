# V0.3 glyph-scale development experiment (not validation)

Baseline: 51463ad; unchanged caption, geometry, strict scoring, and review
policy. This only adds bounded fallback scales when native template matching
fails on large figures. Scale choices were informed by a focused six-panel
SEM diagnostic; do not treat them as independently validated. Evidence from
this path remains template-only and must be corroborated. Competing identities
or materially different locations between successful scales cause abstention.

## Measured on the 15 already-seen source PDF crops

| Measure | Frozen detector | Fallback detector |
|---|---:|---:|
| Correct label identity present among candidates | 32/44 | 38/44 |
| Location passes against the old frozen boxes | 16/44 | 16/44 |
| Location passes on targeted tight-box audit | 12/20 | 18/20 |

All six recovered candidates are from a single SEM figure. The tight audit was
targeted and single-reviewer; no end-to-end or fresh-holdout improvement is
claimed. 44 automated regression tests passed in Box with the two existing
real-paper corpus directories configured. No paper assets are distributed.

## Reproduce

From the worktree in the existing Box main workspace, use its Figure-rebuilt
virtual environment to run compare_pdf_labels.py. It uses the archived
v03-source-comparison registration and frozen detector metadata; predictions
are written before reference boxes are loaded. The companion probe_sem_scale.py
documents the targeted sweep, not a scoring/acceptance run.

For independent reannotation, run prepare_v03_glyph_reannotation.py with
the prior blind-v03-r2 input manifest, source-comparison alignment manifest
and PDF renders. It prepares two separate manual Labelme folders, with no OCR,
old gold or candidate overlays. Next: freeze adjudicated glyph boxes as a new
version, retain old gold, evaluate the baseline and the experimental version,
then run the strict benchmark on a new DOI-disjoint sample. V0.4 stays frozen.

## Falsification: strict PDF panel gate replay

Run replay_pdf_panel_gates.py with the existing Box corpus, alignment and
unassisted OCR archives. It replays OCR evidence into the unchanged panel
engine, writing all prediction manifests before loading the reference. It
projects the old JPEG annotations into verified PDF crop coordinates, so the
result inherits the known approximate glyph annotation and registration error.
It is a development diagnostic, not a new blind set.

Native, scale fallback, and scale fallback plus experimental character boxes:
each 2 correct of 13 answerable; 1 incorrect proposal under the strict gate;
12/15 abstentions including both ambiguous controls. No arm passes. The one
strictly incorrect figure is Materials DOI 10.3390/ma17174218 Fig. 8: caption
and panel bounding boxes pass, but all label box overlaps fail on the projected
old references. Do not describe it as a proven caption misassignment.
The recovered six-panel SEM yields one feasible layout but correctly stays
review-only because template matches lack independent corroboration. The
character-level experiment modifies 5 selected label boxes without changing
proposals or strict verdicts and lowers overlap with the historical oversized
boxes for Fig. 8. Keep both mechanisms experimental. Re-annotate and adjudicate
tight boxes independently and verify on a separately frozen set before any
change to acceptance.
