"""Local PDF figure evidence extraction. Manual region baseline; no LLM."""
from __future__ import annotations
import argparse
import hashlib
import json
import math
from pathlib import Path
import re

import pdfplumber


def sha256_file(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() if hasattr(hashlib, "file_digest") else _digest(f)


def _digest(f):
    h = hashlib.sha256()
    for block in iter(lambda: f.read(1024 * 1024), b""):
        h.update(block)
    return h.hexdigest()


def reference_candidates(pdf, figure_id):
    """Match explicit singular references; preserve ambiguity, never assert pairing."""
    if not re.fullmatch(r"[A-Za-z]*\d+[A-Za-z]?", figure_id):
        raise ValueError("invalid figure ID")
    pattern = re.compile(r"\bfig(?:ure)?\.?\s*" + re.escape(figure_id)
                         + r"(?![A-Za-z0-9])", re.I)
    candidates = []
    for number, page in enumerate(pdf.pages, 1):
        lines = (page.extract_text() or "").splitlines()
        for i, line in enumerate(lines):
            for match in pattern.finditer(line):
                suffix = line[match.end():]
                kind = ("caption_candidate" if not line[:match.start()].strip()
                        and re.match(r"\s*[:.]", suffix) else "reference_candidate")
                candidates.append(dict(page=number, line=i+1, text=line,
                                       match_span=list(match.span()),
                                       context=lines[max(0, i-1):i+3],
                                       kind=kind, status="unverified"))
    return candidates


def extract_region(source, page_number, bbox, output, figure_id=None, dpi=200):
    source, output = Path(source), Path(output)
    bbox = tuple(bbox)
    if len(bbox) != 4 or not all(math.isfinite(v) for v in bbox):
        raise ValueError("bbox must contain four finite coordinates")
    x0, y0, x1, y1 = bbox
    if not (x0 < x1 and y0 < y1 and 72 <= dpi <= 600):
        raise ValueError("invalid bbox or dpi")
    keys = ("x0", "top", "x1", "bottom", "pts", "path", "dash",
            "linewidth", "stroke", "fill", "stroking_color",
            "non_stroking_color", "text", "fontname", "size")
    source_hash = sha256_file(source)
    with pdfplumber.open(source) as pdf:
        if not 1 <= page_number <= len(pdf.pages):
            raise ValueError("page number out of bounds")
        page = pdf.pages[page_number-1]
        crop = page.crop(bbox, strict=True)
        objects = []
        for kind in ("line", "rect", "curve", "char", "image"):
            for index, obj in enumerate(page.objects.get(kind, [])):
                if not all(k in obj for k in ("x0", "top", "x1", "bottom")):
                    continue
                a, b, c, d = (obj[k] for k in ("x0", "top", "x1", "bottom"))
                if c < x0 or a > x1 or d < y0 or b > y1:
                    continue
                objects.append(dict(type=kind, page_object_index=index,
                                    fully_inside=a>=x0 and b>=y0 and c<=x1 and d<=y1,
                                    **{k: obj[k] for k in keys if k in obj}))
        refs = reference_candidates(pdf, figure_id) if figure_id else []
        image = crop.to_image(resolution=dpi).original
        words = crop.extract_words()
        manifest = dict(schema_version="0.1", source_file=source.name,
                        source_sha256=source_hash, page=page_number,
                        page_bbox_pt=list(page.bbox), rotation=page.rotation,
                        bbox_pt=list(bbox), coordinate_space="pdfplumber_page_top_origin_points",
                        crop_size_px=list(image.size), render_dpi=dpi,
                        figure_id_hint=figure_id, native_object_count=len(objects),
                        reference_candidate_count=len(refs),
                        status="manual_region_unverified",
                        warnings=["No automatic figure or axis detection.",
                                  "Native objects are not data series.",
                                  "References and captions are candidates, not verified pairs."])
    if sha256_file(source) != source_hash:
        raise RuntimeError("source changed during extraction")
    output.mkdir(parents=True, exist_ok=False)
    image.save(output / "figure.png")
    for name, value in (("manifest", manifest), ("native_objects", objects),
                        ("words", words), ("references", refs)):
        (output / (name + ".json")).write_text(
            json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False, default=str)
            + "\n", encoding="utf-8")
    return manifest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("pdf", type=Path)
    p.add_argument("--page", type=int, required=True)
    p.add_argument("--bbox", type=float, nargs=4, required=True)
    p.add_argument("--output-dir", type=Path, required=True)
    p.add_argument("--figure-id")
    p.add_argument("--dpi", type=int, default=200)
    a = p.parse_args()
    print(json.dumps(extract_region(a.pdf, a.page, a.bbox, a.output_dir,
                                    a.figure_id, a.dpi), indent=2))


if __name__ == "__main__":
    main()
