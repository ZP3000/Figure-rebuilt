# Figure-rebuilt: deterministic scientific figure evidence engine

## Non-negotiable runtime constraints

- Python-first, local and reproducible. No LLM, generative AI, remote inference, or paid API in runtime.
- Python is the orchestration and scientific logic layer. Native libraries and local conventional OCR are allowed; optional external tools require documented licensing and offline operation.
- Source pixels, native PDF objects, and text evidence are immutable inputs. Estimates, inferred facts, and raw author-reported measurements must be distinguished.
- Ambiguity is an explicit output. Do not fabricate data, labels, units, sample identity, error-bar semantics or scientific conclusions.
- Keep the existing raster-to-editable-SVG/PPTX module as a separate legacy visualization path, not a measurement engine.

## Milestones and acceptance

1. PDF evidence foundation: native objects, words, explicit reference candidates, manual crops, deterministic linear/log10 calibration. Synthetic tests and no silent overwrite. This is a manual-region baseline.
2. Automatic figure inventory: caption detection, multi-column reading order, figure boundaries, multi-panel split, vector/raster/mixed classification. Benchmark against annotated PDFs; report precision and recall per publisher/layout.
3. Quantitative extraction: orthogonal axes, linear/log/reversed scales, categorical axes, bars, scatter, traces, error bars, legends, grayscale/hatches. Use native vector paths first; raster segmentation and local OCR second. Reject unsupported broken/dual axes until explicitly modeled. Multi-tick fit residuals, uncertainty and original-image overlays are required before acceptance.
4. Deterministic semantic compiler: exact figure and panel references, caption and body context, units and variable vocabulary, sample aliases, explicit measurement/condition relationships. Cross-check tables and textual reports, distinguish fitted/predicted/observed values. Rules are versioned and tested; conflicting evidence is retained, not automatically resolved.
5. Domain plug-ins: materials science first (strength, age, XRD, FTIR, Raman, TG/DTG, MIP, SEM/EDS). No unconstrained scientific inference; preserve spectra offsets, normalization, phase labels and error definitions as reported.
6. Batch execution and audit: CLI, versioned JSON/CSV/SQLite, reproducible configuration, content hashes, stable source coordinates, per-stage status, review queue, regression corpus and quantitative benchmarks. Original paper PDFs and figures never committed by default.

## Upstream strategy

Use pdfplumber as a library for native text and geometry; investigate pypdfium2 for rendering, OpenCV/scikit-image for raster algorithms, and Matplotlib for data-driven plots. PDFFigures2 (Scala) and GROBID (Java) are references for layout and scholarly text structure, not required runtime dependencies. WebPlotDigitizer (AGPL-3.0) is an algorithmic reference; do not copy its code into this project unless licensing is explicitly resolved. No third-party source has been vendored in this milestone. Verify license and notices before reusing code, including transitive dependencies. The project is licensed under Apache-2.0 (see LICENSE, NOTICE and docs/THIRD_PARTY_LICENSES.md); verify license and notices again before vendoring any third-party code.

## Benchmark gates

Separate synthetic ground truth from real-paper annotations. Measure figure-region IoU and caption matching, panel identity, axis-scale and unit accuracy, data point error in axis units, series assignment, semantic field precision/recall, rejection rate, and failure types. Use independent holdout PDFs and report coverage together with accuracy. Never claim scientific validity solely from a reconstructed image looking similar.
