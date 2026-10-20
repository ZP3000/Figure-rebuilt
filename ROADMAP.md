# Development roadmap and verification gates

## V1 — reproducible local baseline (implemented, pending environment-level and scientific figure validation)

- [x] Codex skill entry, requirements and CLI contract.
- [x] Local color-quantized contour extraction into editable SVG/PPTX geometry.
- [x] Optional local Tesseract OCR text restoration (when executable installed).
- [x] Original preservation, manifest, warnings and reconstructed preview.
- [x] Optional VTracer full-image artifact (experimental diagnostic; not used as native PPT objects).
- [ ] CI and a real-image acceptance suite on Windows PowerPoint and macOS.
- [ ] Robust object-level z-order, transparency, holes, gradients and curve fidelity.

## V2 — semantic parsing

- [ ] Study Fig2Slide interfaces and implement an **adapter** for semantic grouping, text layout, connectors and raster fallback. Preserve its Apache-2.0 notices if code is copied.
- [ ] Implement alternate Image-to-PPT region segmentation adapter, benchmark the same image set.
- [ ] Expand scene IR with path/shape/text/raster, source boxes, confidence and scientific roles.
- [ ] Create annotation-based gold standards for workflow diagrams, cementitious reaction diagrams, SEM-image composites and dense charts.
- [ ] Exclude SEM/BSE raster panels from automatic fake geometry, preserve scale bars and legends.

## V3 — scientific quality gates

- [ ] Pixel and structural similarity after rendering to original canvas.
- [ ] OCR exact-match audits on chemical species, subscripts, charges and phase labels.
- [ ] Arrow direction and connectivity verification.
- [ ] PPT shape-level editability tests in desktop PowerPoint.
- [ ] Region-level failure report and guided correction of uncertain objects.

## Scope boundaries

No paid API requirement. External Python packages and OCR model weights may need a one-time download; then the reconstruction can run offline. Optional Codex model reasoning is separate from local image processing and is not billed here as an external drawing API. Do not make publication-readiness claims without visual and scientific acceptance.
