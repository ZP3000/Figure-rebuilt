# Figure Rebuilt

Local-first Codex skill to reconstruct existing scientific figure images as editable SVG and PowerPoint objects.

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
