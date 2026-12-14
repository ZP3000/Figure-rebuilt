"""Validate and compare two independent Labelme reviews; never create gold."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import re

from PIL import Image


def overlap(a, b):
    intersection = max(0, min(a[2], b[2])-max(a[0], b[0])) * max(
        0, min(a[3], b[3])-max(a[1], b[1]))
    total = (a[2]-a[0])*(a[3]-a[1]) + (b[2]-b[0])*(b[3]-b[1])
    return intersection / (total - intersection)


def scan(folder, name, sha):
    source = folder / name
    if hashlib.sha256(source.read_bytes()).hexdigest() != sha:
        raise ValueError(f"{folder.name}/{name}: image hash mismatch")
    with Image.open(source) as image:
        width, height = image.size
    review = source.with_suffix(".json")
    if not review.is_file():
        return {}, "missing"
    payload = json.loads(review.read_text())
    if (Path(payload.get("imagePath", "")).name != name
        or payload.get("imageWidth") != width or payload.get("imageHeight") != height):
        raise ValueError(f"{review}: review uses the wrong image or coordinate grid")
    boxes = {}
    for shape in payload["shapes"]:
        label = str(shape["label"]).strip().lower()
        if not re.fullmatch("[a-z]", label) or label in boxes:
            raise ValueError(f"{review}: invalid or duplicate label {label!r}")
        if shape.get("shape_type") != "rectangle" or len(shape["points"]) != 2:
            raise ValueError(f"{review}: {label}: expected a two-corner rectangle")
        (u,v),(x,y) = shape["points"]
        if not all(isinstance(p,(float,int)) and math.isfinite(p) for p in (u,v,x,y)):
            raise ValueError(f"{review}: {label}: invalid point")
        left,right = sorted((u,x))
        top,bottom = sorted((v,y))
        if not (0 <= left < right <= width and 0 <= top < bottom <= height):
            raise ValueError(f"{review}: {label}: invalid geometry")
        boxes[label] = [left,top,right,bottom]
    return boxes, "reviewed"


def compare(pack, min_iou=.75):
    if not 0 < min_iou <= 1:
        raise ValueError("Reviewer triage IoU must be in (0, 1]")
    rows = []
    figures = json.loads((pack / "manifest.json").read_text())
    for figure in figures:
        name = figure["image"]
        if Path(name).name != name:
            raise ValueError("Unsafe image name")
        a,sa = scan(pack/"reviewer-a", name, figure["sha256"])
        b,sb = scan(pack/"reviewer-b", name, figure["sha256"])
        labels = []
        for label in sorted(a.keys() | b.keys()):
            left,right = a.get(label),b.get(label)
            score = overlap(left,right) if left is not None and right is not None else None
            verdict = ("missing_from_one_review" if score is None else
                       "box_disagreement" if score < min_iou else "agreement_candidate")
            labels.append(dict(label=label, reviewer_a=left, reviewer_b=right,
                               iou=score, verdict=verdict))
        rows.append(dict(figure_id=figure["figure_id"], reviewer_a=sa, reviewer_b=sb,
                         labels=labels))
    return dict(creates_gold=False, reviewer_iou_for_triage=min_iou, figures=rows,
                both_completed=sum(r["reviewer_a"]==r["reviewer_b"]=="reviewed" for r in rows),
                agreement_candidates=sum(v["verdict"]=="agreement_candidate" for r in rows for v in r["labels"]),
                disagreements=sum(v["verdict"]!="agreement_candidate" for r in rows for v in r["labels"]))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--min-iou", type=float, default=.75)
    args = p.parse_args()
    results = compare(args.pack, args.min_iou)
    with args.out.open("x") as fh:
        json.dump(results, fh, indent=2)
        fh.write("\n")
    print(f"Both reviews completed for {results['both_completed']} / {len(results['figures'])} figures; no gold created.")


if __name__ == "__main__":
    main()
