# Can registration offset explain the Fig. 8 label failures?

This is a diagnostic of the already-seen development corpus from the PDF gate
replay, not a blind result or a new reference. It reads frozen predictions and
reference boxes; nothing in detection or scoring changes.

For axis-aligned boxes, under any translation the largest possible overlap is
the smaller width times the smaller height. Center alignment attains this
bound. Substitute that intersection into IoU to get an exact ceiling at the
existing sizes. The diagnostic first verifies the manifest/asset identities and
reproduces the archived label IoUs.

| Arm, 10 proposed labels each | Fig. 8 label a | Fig. 8 label b | Fig. 8 label c |
| --- | ---: | ---: | ---: |
| Native / multiscale: measured IoU | 0.352 | 0.348 | 0.358 |
| Native / multiscale: translation ceiling | 0.401 | 0.401 | 0.454 |
| Multiscale + character boxes: measured IoU | 0.271 | 0.312 | 0.285 |
| Multiscale + character boxes: translation ceiling | 0.316 | 0.346 | 0.376 |

At the frozen label IoU gate of 0.50, even independently shifting each of the
three labels by arbitrary amounts cannot resolve the mismatch. This rules
out a pure translation explanation **at the frozen extents**. It does not
distinguish a too-small prediction, differently defined reference extents,
or a registration error that alters size or orientation. None of these results
validates the pairings or justifies padding boxes to pass. Compare blinded
native-grid annotations before deciding which extents are correct.

Run against the same local data used for the PDF replay:

```sh
python benchmarks/dot_v03_glyph_scale/diagnose_label_box_extent.py \
  --original-inputs "$BASE/blind-v03-r2/inputs.json" \
  --reference "$BASE/blind-v03-r2/gold.json" \
  --replay "$BASE/v03-dot-pdf-gates"
```
