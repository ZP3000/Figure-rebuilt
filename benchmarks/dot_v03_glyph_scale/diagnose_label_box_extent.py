"""Diagnose strict label-IoU failures without changing the acceptance gate."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def size(box):
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    if not all(math.isfinite(v) for v in box) or not (w > 0 and h > 0):
        raise ValueError("nonfinite or empty bounding box")
    return w, h


def metrics(prediction, reference):
    """Maximum IoU over arbitrary translation, holding both sizes fixed."""
    pw, ph = size(prediction)
    rw, rh = size(reference)
    a, b, c, d = prediction
    x, y, z, t = reference
    overlap = max(0, min(c, z) - max(a, x)) * max(0, min(d, t) - max(b, y))
    max_overlap = min(pw, rw) * min(ph, rh)
    area_sum = pw * ph + rw * rh
    actual = overlap / (area_sum - overlap)
    ceiling = max_overlap / (area_sum - max_overlap)
    return dict(actual_iou=round(actual, 6), translation_ceiling=round(ceiling, 6),
                extent_mismatch_needed=ceiling < 0.5,
                prediction_width_over_reference=round(pw/rw, 6),
                prediction_height_over_reference=round(ph/rh, 6))


def project(box, transform, source_size, target_size):
    """Map all four JPEG box corners into PDF pixels; do not clip."""
    x0, y0, x1, y1 = box
    size(box)
    sx, sy = [t / s for s, t in zip(source_size, target_size, strict=True)]
    ux, uy = transform
    xs, ys = [], []
    for x, y in ((x0, y0), (x0, y1), (x1, y0), (x1, y1)):
        xs.append(sx * (ux[0]*x + ux[1]*y + ux[2]))
        ys.append(sy * (uy[0]*x + uy[1]*y + uy[2]))
    return [min(xs), min(ys), max(xs), max(ys)]


def indexed(rows):
    index = {row["id"]: row for row in rows}
    if len(rows) != len(index):
        raise ValueError("duplicate figure ID")
    return index


def audit(original_inputs, reference, replay_inputs, predictions, report):
    gold, trace, preds, scored = map(read, (reference, replay_inputs, predictions, report))
    if (gold["inputs_sha256"] != digest(original_inputs)
            or preds["inputs_sha256"] != digest(replay_inputs)
            or preds["mode"] != "ocr_only_no_gold_hints"):
        raise ValueError("replay input provenance mismatch")
    original = indexed(read(original_inputs)["figures"])
    known = indexed(gold["figures"])
    aligned = indexed(trace)
    predicted = indexed(preds["figures"])
    scores = indexed(scored["rows"])
    if not (known.keys() == aligned.keys() == original.keys() == predicted.keys() == scores.keys()):
        raise ValueError("figure IDs differ across replay files")
    rows = []
    for key, row in scores.items():
        if row["verdict"] == "review_required":
            continue
        g, a, p = known[key], aligned[key], predicted[key]
        cap = hashlib.sha256(a["caption"].encode()).hexdigest()
        if not (g["image_sha256"] == original[key]["image_sha256"] == a["jpeg_image_sha256"]
                and p["image_sha256"] == a["pdf_image_sha256"]
                and p["caption_sha256"] == g["caption_sha256"] == cap):
            raise ValueError(f"image or caption provenance mismatch: {key}")
        result = p["result"]
        if (result["status"] != "candidate_requires_independent_review"
                or len(result["layouts"]) != 1):
            raise ValueError(f"stored gate proposal disagrees with predictions: {key}")
        candidate = {panel["label"]: panel for panel in result["layouts"][0]}
        ref = {panel["label"]: panel for panel in g["panels"]}
        for label, panel in ref.items():
            if label not in candidate:
                continue
            box = project(panel["label_bbox_px"], a["warp"], a["jpeg_size"], a["pdf_size"])
            values = metrics(candidate[label]["label_evidence"]["bbox_px"], box)
            reported = next(x["label_iou"] for x in row["panels"] if x["label"] == label)
            if abs(values["actual_iou"] - reported) > 0.000051:
                raise ValueError(f"cannot reproduce stored label overlap: {key}/{label}")
            rows.append(dict(id=key, label=label,
                             figure_verdict=row["verdict"], **values))
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--original-inputs", type=Path, required=True)
    p.add_argument("--reference", type=Path, required=True)
    p.add_argument("--replay", type=Path, required=True)
    args = p.parse_args()
    runs = {}
    for arm in ("native", "scaled", "scaled_plus_char_boxes"):
        runs[arm] = audit(args.original_inputs, args.reference,
                          args.replay/"replay_inputs.json",
                          args.replay/(arm+"_predictions.json"), args.replay/(arm+"_score.json"))
    print(json.dumps(runs, indent=2, allow_nan=False))
