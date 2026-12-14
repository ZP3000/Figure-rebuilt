# Figure Rebuilt

**Scientific Figure Extraction, Data Reconstruction and Semantic Understanding Engine**

A Python-first, local scientific PDF evidence engine. The runtime must not depend on large language models, generative AI or remote inference services. Original figure evidence, numeric estimates and semantic claims are distinct, and unresolved fields remain unresolved.

## V0.3 Alpha 2 — development preview

See [Alpha 2 release notes](docs/RELEASE_V0.3_ALPHA2.md) and
[development audit](benchmarks/alpha2_legend/README.md). New capabilities
include local multi-column legends, native PDF text candidates, rotated
category labels and review-only shared texture/category associations.
No scientific acceptance or numerical extraction is implied.

## V0.3 Alpha 1 — development preview

The Alpha is an experimental, review-only release, not a validated scientific data extractor. See [release notes and installation instructions](docs/RELEASE_V0.3_ALPHA.md).

```sh
python -m pip install -r requirements.txt
# Install Tesseract (English language data) and put it on PATH first.
python figure_rebuilt.py doctor
python figure_rebuilt.py pdf paper.pdf --output review-output
```

The new CLI checks dependencies and returns nonzero on missing or failed requested reports. No automatic coordinate/value reconstruction. Existing manual and legacy entry points remain available.

## PDF evidence foundation (experimental)

Install with `python -m pip install -r requirements.txt`. Extract an explicitly chosen region, preserving original native geometry, text and figure-reference candidates:

```bash
python skills/figure-rebuilt/scripts/pdf_evidence.py paper.pdf --page 2 --bbox 40 100 500 350 --figure-id 2 --output-dir evidence
```

Coordinates are PDF page points in pdfplumber's top-origin space; pages are 1-based. The output includes a PNG, native objects, word positions, unverified reference candidates, source SHA-256 and a manifest. The caller selects the region; automatic figure detection and semantic pairing are not implemented yet.

Calibrate manually selected points with linear or log10 axes:

```bash
python skills/figure-rebuilt/scripts/digitize_points.py anchors.json --output digitized.json
```

Example input:

```json
{"coordinate_space":"crop_pixels","x_axis":{"position0":0,"value0":0,"position1":100,"value1":10},"y_axis":{"position0":100,"value0":0,"position1":0,"value1":50},"series":[{"id":"M1","points":[[20,40]]}]}
```

Produces x=2, y=30 with the supplied source coordinates preserved. This is not automatic point selection. Out-of-range positions and invalid axes are rejected. See [development roadmap](ROADMAP.md) for remaining work.

## Legacy editable image reconstruction

Optional local-first tool to reconstruct existing scientific figure images as editable SVG and PowerPoint objects.

**Status: MVP / experimental.** This is not yet a semantically complete image-to-vector reconstruction engine. The first implementation extracts editable contours and optionally restores OCR text, with conservative warnings. It does **not** call paid drawing APIs.

## Install

Requires Python 3.10+.

```bash
python -m pip install -r requirements.txt
# Optional but recommended: install the Tesseract OCR executable and add it to PATH.
# Optional: python -m pip install vtracer
```

Copy the `skills/figure-rebuilt` folder to `~/.codex/skills/figure-rebuilt`, restart Codex, then invoke: "Use figure-rebuilt to reconstruct this image as editable PPTX."

## Quick start

```bash
python skills/figure-rebuilt/scripts/rebuild.py input.png --output-dir output --ocr auto
python skills/figure-rebuilt/scripts/rebuild.py input.png --output-dir output --ocr off --colors 6
python skills/figure-rebuilt/scripts/rebuild.py input.png --output-dir output --ocr auto --vtracer
```

Outputs: `reconstructed.pptx` (native polygon shapes and text boxes), `reconstructed.svg` (editable paths/text), `manifest.json` (provenance, warnings and object counts), `preview.png` (reconstructed preview). Input is never overwritten. The SVG path exporter and PPT native reconstruction share a common scene representation; a separate optional VTracer output is generated if installed.

## Current limits

- Region extraction is color-quantized, not genuine semantic understanding. Photographs, SEM/BSE images and dense texture should remain raster; avoid treating false segmented contours as scientifically meaningful objects.
- OCR is optional. Without an installed Tesseract engine, text will **not** be recovered as editable text; the manifest records this.
- Complex gradients, transparency, compound holes and nested scientific structures are not accurately preserved in MVP.
- Figures must be visually and scientifically checked before publication; inspect chemistry labels, bonding, phase boundaries and arrow directions manually.
- Editing SVG in Illustrator or Inkscape is possible. PPT freeform editing support depends on desktop PowerPoint.

## Planned architecture

1. Fig2Slide-inspired semantic parsing and image-region classification (adapter, not vendored).
2. Image-to-PPT-inspired region analysis and layout reconstruction (adapter, not vendored).
3. VTracer for selected vectorizable regions; avoid tracing photographs.
4. A typed scene intermediate representation (IR), with OCR text, native shapes, vector paths, raster fallback and per-object confidence.
5. Round-trip render, geometry checks, scientific-content review and regression fixtures.

Upstream references: [Fig2Slide](https://github.com/Yutao-Yang/fig2slide) (Apache-2.0), [Image-to-PPT](https://github.com/7zSun/Image-to-PPT) (Apache-2.0), [VTracer](https://github.com/visioncortex/vtracer) (MIT). This repository currently links to these projects but does not redistribute their code.

See [ROADMAP.md](ROADMAP.md) for acceptance gates. See [skills/figure-rebuilt/SKILL.md](skills/figure-rebuilt/SKILL.md) for agent behavior.

## Automatic figure inventory (V0.2 experimental)

```bash
python skills/figure-rebuilt/scripts/figure_inventory.py paper.pdf --output inventory.json
```

Generates candidate captions, reference lines, native geometry and visible-ink-refined figure regions. Outputs are proposals, not certified figure identities. See [benchmark results](benchmarks/README.md) for the pinned two-paper regression set, acceptance gates and known limits.

## Two-panel segmentation (V0.3 prototype)

```bash
python skills/figure-rebuilt/scripts/panel_split.py figure.png --expected-count 2 --output panels.json
```

Returns ranked, unverified horizontal or vertical whitespace-cut proposals in half-open image pixel coordinates. Expected panel count must be provided. It does not infer labels or establish panel semantics; a shared frame or touching regions may prevent segmentation. Four real-figure exploratory outcomes are saved in benchmarks/v03_prototype_results.json; these are not a V0.3 acceptance benchmark.

### V0.3 labelled multi-panel development

```sh
python skills/figure-rebuilt/scripts/panel_layout.py figure.png --caption-file caption.txt --ocr --output panel_candidates.json
```

The new local geometry and caption pipeline handles explicit prefix/suffix
panel markers, shared-frame candidates and review-only shared-content
hypotheses. Outputs are never automatically eligible for database export.
See [blind benchmark protocol](benchmarks/V03_PROTOCOL.md) for independent
manual annotations, separate prediction and scoring, and acceptance criteria.
V0.4 automatic coordinate reading remains frozen until V0.3 scientific acceptance.

### V0.3 repair round 1

Multi-scale local OCR, explicit caption clause grammar, graphical-core
adjudication, and evidence-linked magnification relationships are implemented.
Use optional --context-file for original body references. All proposed
associations remain unverified. [Development regression results](benchmarks/v03_repair_round1/README.md)
are not independent acceptance. V0.4 remains frozen.

### V0.3 modular evidence engine (experimental branch)

The modular engine is separate from the frozen legacy implementation.
Use `panel_engine.py` for local image/caption analysis and
`benchmarks/evaluate_v03_modular.py` for unassisted inference and separate
stage diagnostics. See [modular development checkpoint](benchmarks/v03_modular_checkpoint/README.md).
The end-to-end V0.3 gate is unchanged and has not passed. V0.4 is frozen.

### Experimental scale-aware label engine

`panel_engine.py --label-strategy scale-aware` uses original-source coordinate
mapping, normalized image and core scales, local OCR and component punctuation
evidence. The default remains baseline; this opt-in mode remains review-only.
[DOI-disjoint holdout R3](benchmarks/v03_scale_engine_holdout/README.md) found no
net label-recall gain and one lost correct priority. V0.3 is not accepted.

### Experimental anchor-guided geometry

`panel_engine.py --geometry-strategy anchor` uses label-aligned local cutting,
grid proposals, plot-stroke protection and review-only shared region hypotheses.
The baseline remains the default. See [geometry checkpoint](benchmarks/v03_anchor_geometry/README.md)
for independent R4 failure and subsequent development repair. See the
[scientific semantic association plan](docs/SCIENTIFIC_SEMANTIC_ASSOCIATION.md).
V0.3 remains unaccepted and V0.4 remains frozen.

### Scientific semantic association prototype (S0–S3)

`scientific_semantics.py article.html --output graph.json` builds review-only
scientific association candidates from local PMC HTML or JATS XML. It preserves
literal caption spans, native cross-references, explicit mixture table cells
and document-local specimen codes. No numerical extraction or database import.
See [implementation and automatic source audit](benchmarks/v03_semantics_s0_s3/README.md).

### V0.3 RC1 integrated review pipeline

`skills/figure-rebuilt/scripts/v03_pipeline.py` links local native document
and figure assets, appearance-aware labels, anchor geometry, caption/recipe
evidence, plot title OCR and legend-style candidates. See the
[RC1 reproducibility report](benchmarks/v03_rc1/README.md).
Historical geometry coverage is 28/34, with one failing crop; scientific
accuracy is unvalidated and V0.3 has not passed acceptance. No V0.4.

### V0.3 RC2 — PDF-only and series association candidates

`python skills/figure-rebuilt/scripts/pdf_semantic_pipeline.py article.pdf --output new-report-dir`
accepts a local PDF directly, inventories figure/caption candidates, renders
them and builds review-only semantic reports with source/pixel evidence.
Series candidates link legend styles, sample/recipe identities and fixed or
variable conditions. See [RC2 development audit](benchmarks/v03_rc2/README.md).
Full scientific association remains incomplete and V0.3 is not accepted.

## License

Figure-rebuilt is licensed under the Apache License, Version 2.0.
See [LICENSE](LICENSE) for the full text and [NOTICE](NOTICE) for
attribution. Third-party dependency licenses are listed in
[docs/THIRD_PARTY_LICENSES.md](docs/THIRD_PARTY_LICENSES.md).
