---
name: figure-rebuilt
description: Local-first reconstruction of existing scientific PNG/JPEG/TIFF diagrams into editable SVG and native PowerPoint shapes and text. Use for image-to-editable-PPT, vector reconstruction, scientific schematic tracing; do not use to invent scientific mechanisms or transcribe quantitative data plots.
---

# Figure Rebuilt

Use this skill when a user supplies **an existing figure** and requests editable SVG/PPTX reconstruction. It is not a new-illustration generator.

## Workflow

1. Preserve the source image unchanged. Confirm usage rights if the source is a third-party copyrighted figure.
2. Identify image type: diagram/schematic versus micrograph/photo/chart. Micrographs and photos are not candidates for semantic path reconstruction; leave those regions as raster in a future mixed-scene pipeline. Do not invent structure.
3. Check runtime with `python -c "import cv2,numpy,PIL,pptx,pytesseract"`. Tesseract executable is an optional dependency; check `tesseract --version`.
4. Run `python <skill-root>/scripts/rebuild.py <image> --output-dir <new-output-dir> --ocr auto`. Optional `--vtracer` requires the `vtracer` Python module. Review generated warnings.
5. Open the actual `preview.png` and inspect `reconstructed.svg`/`reconstructed.pptx` using a suitable renderer. Inspect labels, arrows, z-order, scientific correctness, holes, gradients, geometry and editability. Do not call the job done solely because it exported files.
6. Report honest limits and the exact paths of deliverables; do not claim native editability for untouched raster image regions.
7. Never silently call third-party APIs, upload images, install binaries, incur fees, or edit original files.

**MVP boundary:** extraction uses color-quantized contours with local OCR. It provides a reproducible baseline, **not** guaranteed semantic reconstruction. For high-fidelity figures, manually annotate regions and later use Fig2Slide/Image-to-PPT adapter implementations. The source is the ground truth, not the generated polygons.

## Safety and provenance

- No remote image or OCR API is used by this code.
- Do not erase data labels without confirmed OCR extraction; missing OCR should be recorded.
- Do not vectorize SEM/BSE photos, analytical plots or experimental evidence as though the resulting paths reproduce original measurements.
- Never state that Fig2Slide or Image-to-PPT is integrated until its adapter is implemented and tested.


## Project direction

The broader repository is now a deterministic Python scientific PDF evidence engine. This optional legacy skill is only a convenience wrapper for raster-to-editable reconstruction; no LLM is required or permitted in the software runtime. Use `pdf_evidence.py` and `digitize_points.py` for the separate experimental evidence pipeline. Do not confuse traced contours with recovered experimental data.
