#!/usr/bin/env python3
"""Offline, experimental scientific figure -> editable SVG/PPTX baseline."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import shutil
import xml.etree.ElementTree as ET

import cv2
import numpy as np
from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt
from pptx.enum.shapes import MSO_SHAPE

SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NS)


def find_text(image: Image.Image, mode: str, warnings: list[str]):
    if mode == "off":
        warnings.append("OCR disabled; text may be included in traced contours.")
        return []
    if shutil.which("tesseract") is None:
        if mode == "required":
            raise RuntimeError("Tesseract executable not found on PATH")
        warnings.append("Tesseract unavailable: no editable text extracted.")
        return []
    import pytesseract
    try:
        data = pytesseract.image_to_data(image, config="--psm 11",
                                         output_type=pytesseract.Output.DICT)
    except Exception as exc:
        if mode == "required":
            raise RuntimeError("OCR failed") from exc
        warnings.append("OCR failed: no editable text extracted.")
        return []
    words = []
    for i, raw in enumerate(data["text"]):
        t = raw.strip()
        if t and float(data["conf"][i]) >= 50:
            words.append(dict(text=t, x=int(data["left"][i]), y=int(data["top"][i]),
                              w=int(data["width"][i]), h=int(data["height"][i]),
                              confidence=float(data["conf"][i])))
    if not words:
        warnings.append("OCR returned no confident words; verify text manually.")
    return words


def build_scene(img: Image.Image, colors: int, min_area: int, ocr: str):
    width, height = img.size
    warnings: list[str] = []
    words = find_text(img, ocr, warnings)
    rgb = np.asarray(img.convert("RGB")).copy()
    clean = rgb.copy()
    if words:
        mask = np.zeros((height, width), dtype=np.uint8)
        for word in words:
            x, y, w, h = (word[k] for k in ("x", "y", "w", "h"))
            cv2.rectangle(mask, (max(0, x-2), max(0, y-2)),
                          (min(width-1, x+w+2), min(height-1, y+h+2)), 255, -1)
        clean = cv2.cvtColor(
            cv2.inpaint(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), mask, 3, cv2.INPAINT_TELEA),
            cv2.COLOR_BGR2RGB)
        warnings.append("OCR regions were inpainted for tracing; inspect nearby arrows/lines.")
    samples = clean.reshape((-1, 3)).astype(np.float32)
    cv2.setRNGSeed(19)
    _, labels, centroids = cv2.kmeans(
        samples, colors, None,
        (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 25, 0.5),
        3, cv2.KMEANS_PP_CENTERS)
    label_image = labels.reshape((height, width))
    background = tuple(int(v) for v in clean[0, 0])
    regions = []
    for idx, centroid in enumerate(centroids):
        color = tuple(int(max(0, min(255, round(c)))) for c in centroid)
        if sum(abs(a-b) for a, b in zip(color, background)) < 40:
            continue
        bitmap = (label_image == idx).astype(np.uint8) * 255
        count, components, stats, _ = cv2.connectedComponentsWithStats(bitmap, 8)
        for component in range(1, count):
            if int(stats[component, cv2.CC_STAT_AREA]) < min_area:
                continue
            part = (components == component).astype(np.uint8) * 255
            contours, _ = cv2.findContours(part, cv2.RETR_EXTERNAL,
                                           cv2.CHAIN_APPROX_SIMPLE)
            for contour in contours:
                perimeter = cv2.arcLength(contour, True)
                if perimeter == 0:
                    continue
                poly = cv2.approxPolyDP(contour, max(0.6, perimeter * 0.0015), True)
                points = [[int(p[0][0]), int(p[0][1])] for p in poly]
                if len(points) >= 3:
                    regions.append(dict(points=points, color=list(color)))
    warnings.append("Contours are color segments, not validated scientific objects.")
    warnings.append("Compound holes, transparency, gradients and stacking may be inaccurate.")
    return dict(width=width, height=height, background=list(background),
                regions=regions, words=words), warnings


def write_svg(scene, path: Path):
    w, h = scene["width"], scene["height"]
    root = ET.Element(f"{{{SVG_NS}}}svg",
                      {"width": str(w), "height": str(h), "viewBox": f"0 0 {w} {h}"})
    bg = scene["background"]
    ET.SubElement(root, f"{{{SVG_NS}}}rect",
                  {"width": str(w), "height": str(h),
                   "fill": f"rgb({bg[0]},{bg[1]},{bg[2]})"})
    for region in scene["regions"]:
        coords = " ".join(f"{x},{y}" for x, y in region["points"])
        c = region["color"]
        ET.SubElement(root, f"{{{SVG_NS}}}polygon",
                      {"points": coords, "fill": f"rgb({c[0]},{c[1]},{c[2]})"})
    for word in scene["words"]:
        el = ET.SubElement(root, f"{{{SVG_NS}}}text",
                           {"x": str(word["x"]), "y": str(word["y"]+word["h"]),
                            "font-family": "Arial",
                            "font-size": str(max(7, word["h"])), "fill": "#111111"})
        el.text = word["text"]
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def write_pptx(scene, path: Path):
    width, height = scene["width"], scene["height"]
    pres = Presentation()
    pres.slide_width = Inches(width/100)
    pres.slide_height = Inches(height/100)
    slide = pres.slides.add_slide(pres.slide_layouts[6])
    bg = scene["background"]
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = RGBColor(*bg)
    scale = pres.slide_width / width
    for reg in scene["regions"]:
        pts = reg["points"]
        # python-pptx builds true editable PowerPoint freeform polygons
        builder = slide.shapes.build_freeform(
            pts[0][0], pts[0][1], scale=scale)
        builder.add_line_segments([tuple(p) for p in pts[1:]], close=True)
        shape = builder.convert_to_shape()
        shape.fill.solid()
        shape.fill.fore_color.rgb = RGBColor(*reg["color"])
        shape.line.fill.background()
    for word in scene["words"]:
        x, y, w, h = (word[k] for k in ("x", "y", "w", "h"))
        box = slide.shapes.add_textbox(int(x*scale), int(y*scale),
                                       int(max(w, 2)*scale), int(max(h*1.4, 3)*scale))
        tf = box.text_frame
        tf.clear()
        tf.word_wrap = False
        tf.margin_left = tf.margin_right = 0
        tf.margin_top = tf.margin_bottom = 0
        run = tf.paragraphs[0].add_run()
        run.text = word["text"]
        run.font.name = "Arial"
        run.font.size = Pt(max(6, h * 72/100))
    pres.save(path)


def preview(scene, path: Path):
    img = Image.new("RGB", (scene["width"], scene["height"]), tuple(scene["background"]))
    draw = ImageDraw.Draw(img)
    for reg in scene["regions"]:
        draw.polygon([tuple(p) for p in reg["points"]], fill=tuple(reg["color"]))
    for word in scene["words"]:
        draw.text((word["x"], word["y"]), word["text"], fill=(17, 17, 17))
    img.save(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--colors", type=int, default=8)
    parser.add_argument("--min-area", type=int, default=25)
    parser.add_argument("--ocr", choices=["auto", "off", "required"], default="auto")
    parser.add_argument("--vtracer", action="store_true")
    args = parser.parse_args()
    if not args.image.is_file():
        parser.error("Input image not found")
    if not 2 <= args.colors <= 32:
        parser.error("--colors must be between 2 and 32")
    if args.min_area < 1:
        parser.error("--min-area must be >= 1")
    img = Image.open(args.image).convert("RGB")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    scene, warnings = build_scene(img, args.colors, args.min_area, args.ocr)
    write_svg(scene, args.output_dir / "reconstructed.svg")
    write_pptx(scene, args.output_dir / "reconstructed.pptx")
    preview(scene, args.output_dir / "preview.png")
    if args.vtracer:
        try:
            import vtracer
            # VTracer accepts PNG source; use private local intermediate.
            temp = args.output_dir / "vtracer_input.png"
            img.save(temp)
            try:
                vtracer.convert_image_to_svg_py(str(temp),
                    str(args.output_dir / "vtracer_full.svg"),
                    colormode="color", hierarchical="stacked")
            finally:
                temp.unlink(missing_ok=True)
        except ImportError:
            warnings.append("VTracer not installed; optional full-image SVG skipped.")
        except Exception as exc:
            warnings.append(f"VTracer failed: {type(exc).__name__}")
    manifest = dict(source=str(args.image.resolve()), size=[scene["width"], scene["height"]],
                    native_shapes=len(scene["regions"]), editable_words=len(scene["words"]),
                    colors=args.colors, min_area=args.min_area, ocr=args.ocr,
                    warnings=warnings, status="experimental_unverified")
    (args.output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
