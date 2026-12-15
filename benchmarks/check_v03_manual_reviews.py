"""Validate two manual V0.3 review responses; never write gold or predict."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct


def sha(data):
    return hashlib.sha256(data).hexdigest()


def index(rows, key):
    if not isinstance(rows, list):
        raise ValueError(f"{key}: expected list")
    out = {}
    for row in rows:
        k = row.get(key)
        if not isinstance(k, str) or not k.strip() or k in out:
            raise ValueError(f"missing or duplicate {key}: {k!r}")
        out[k] = row
    return out


def load_inputs(path):
    data = path.read_bytes()
    items = index(json.loads(data)["figures"], "id")
    if not items:
        raise ValueError("empty review set")
    root = path.parent.resolve()
    for id, item in items.items():
        img = (root / item["image"]).resolve()
        if not img.is_relative_to(root):
            raise ValueError(f"{id}: image outside review directory")
        raw = img.read_bytes()
        if sha(raw) != item["image_sha256"]:
            raise ValueError(f"{id}: image checksum does not match")
        if raw[:8] != b"\x89PNG\r\n\x1a\n" or raw[12:16] != b"IHDR":
            raise ValueError(f"{id}: expected original PNG")
        dims = list(struct.unpack(">II", raw[16:24]))
        if dims != item["crop_dimensions_px"] or min(dims) < 1:
            raise ValueError(f"{id}: dimensions do not match")
    return sha(data), items


def load_package_pair(path_a, path_b):
    """Validate both copies against their local PNGs, not just the same manifest."""
    if path_a.resolve() == path_b.resolve():
        raise ValueError("expected two separate reviewer package paths")
    digest, items = load_inputs(path_a)
    digest_b, _ = load_inputs(path_b)
    if digest_b != digest:
        raise ValueError("reviewer packages do not share the same frozen manifest")
    return digest, items


def valid_box(box, width, height):
    return (isinstance(box, list) and len(box) == 4
            and all(type(v) is int for v in box)
            and 0 <= box[0] < box[2] <= width
            and 0 <= box[1] < box[3] <= height)


def valid_span(span, caption):
    return (isinstance(span,list) and len(span)==2
            and all(type(v) is int for v in span)
            and 0 <= span[0] < span[1] <= len(caption)
            and bool(caption[span[0]:span[1]].strip()))


def overlaps(a,b):
    return max(a[0],b[0]) < min(a[1],b[1])


def check_review(review, inputs_sha, items):
    reviewer = review.get("reviewer_id")
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValueError("reviewer_id must be declared")
    if review.get("inputs_sha256") != inputs_sha:
        raise ValueError("reviewer used a different frozen input")
    rows = index(review["figures"], "id")
    if set(rows) != set(items):
        raise ValueError("review is incomplete or contains unrequested figures")
    for id, row in rows.items():
        item = items[id]
        caption = item["caption"]
        if row.get("image_sha256") != item["image_sha256"]:
            raise ValueError(f"{id}: reviewer used another image")
        if row.get("caption_sha256") != sha(caption.encode("utf-8")):
            raise ValueError(f"{id}: reviewer used another caption")
        if type(row.get("answerable")) is not bool:
            raise ValueError(f"{id}: answerable must be a boolean")
        if not row["answerable"] and (not isinstance(row.get("reason"), str) or not row["reason"].strip()):
            raise ValueError(f"{id}: an abstention needs a reason")
        panels = index(row["panels"], "label")
        if row["answerable"] and len(panels) < 2:
            raise ValueError(f"{id}: answerable multi-panel figure needs at least two panels")
        dims = item["crop_dimensions_px"]
        seen_spans = []
        scope_spans = []
        for label, panel in panels.items():
            if not re.fullmatch(r"[A-Za-z][A-Za-z0-9]{0,7}", label):
                raise ValueError(f"{id}: use bare visible label, such as a or A1")
            if not all(valid_box(panel.get(k), *dims) for k in ("bbox_px", "label_bbox_px")):
                raise ValueError(f"{id}/{label}: box outside PNG or not half-open integer")
            scope = panel.get("semantic_scope_span")
            if "semantic_scope_span" in panel:
                if not valid_span(scope,caption):
                    raise ValueError(f"{id}/{label}: invalid semantic scope span")
                scope_spans.append((label,scope))
            span = panel.get("caption_span")
            if span is None and not row["answerable"]:
                continue
            if not valid_span(span,caption):
                raise ValueError(f"{id}/{label}: invalid caption span")
            if row["answerable"] and any(overlaps(span,other) for other in seen_spans):
                raise ValueError(f"{id}: shared clause or overlapping spans cannot be distinct paired captions")
            seen_spans.append(span)
        for label,scope in scope_spans:
            if any(overlaps(scope,other) for other in seen_spans):
                raise ValueError(f"{id}/{label}: semantic scope overlaps a panel-specific caption span")
        shared = row.get("shared_regions", [])
        if not isinstance(shared, list):
            raise ValueError(f"{id}: shared_regions must be a list")
        for region in shared:
            if (not isinstance(region.get("role"), str) or not region["role"].strip()
                    or not valid_box(region.get("bbox_px"), *dims)):
                raise ValueError(f"{id}: invalid shared region")
    return reviewer.strip(), rows


def box_iou(a, b):
    inter = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    return inter / ((a[2]-a[0])*(a[3]-a[1]) + (b[2]-b[0])*(b[3]-b[1]) - inter)


def compare(sha_value, items, a, b):
    id_a, rows_a = check_review(a, sha_value, items)
    id_b, rows_b = check_review(b, sha_value, items)
    if id_a.casefold() == id_b.casefold():
        raise ValueError("two responses must declare different reviewer IDs")
    disagreements = []
    for id in items:
        x, y = rows_a[id], rows_b[id]
        flags = []
        if x["answerable"] != y["answerable"]:
            flags.append("answerability")
        if not x["answerable"] and not y["answerable"] and x["reason"].strip() != y["reason"].strip():
            flags.append("reason_differs_read_manually")
        panes = index(x["panels"], "label"), index(y["panels"], "label")
        if set(panes[0]) != set(panes[1]):
            flags.append("visible_labels")
        for label in sorted(panes[0].keys() & panes[1].keys()):
            px, py = panes[0][label], panes[1][label]
            if px.get("caption_span") != py.get("caption_span"):
                flags.append(f"{label}:caption_span")
            if px.get("semantic_scope_span") != py.get("semantic_scope_span"):
                flags.append(f"{label}:semantic_scope_span")
            if box_iou(px["bbox_px"], py["bbox_px"]) < .90:
                flags.append(f"{label}:panel_box")
            if box_iou(px["label_bbox_px"], py["label_bbox_px"]) < .50:
                flags.append(f"{label}:label_box")
        shared = [sorted((z["role"], z["bbox_px"]) for z in q.get("shared_regions", [])) for q in (x,y)]
        if shared[0] != shared[1]:
            flags.append("shared_regions")
        if flags:
            disagreements.append(dict(id=id, discrepancies=flags))
    return dict(inputs_sha256=sha_value, figures=len(items), disagreements=disagreements,
                reviewer_independence_verified=False, gold_written=False, requires_adjudication=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("inputs", "review-a", "review-b", "output"):
        p.add_argument("--"+name, required=True, type=Path)
    p.add_argument("--inputs-b", type=Path, help="Second reviewer's own copy of the frozen manifest")
    args = p.parse_args()
    digest, items = (load_package_pair(args.inputs, args.inputs_b)
                     if args.inputs_b is not None else load_inputs(args.inputs))
    report = compare(digest, items, json.loads(args.review_a.read_text(encoding="utf-8")), json.loads(args.review_b.read_text(encoding="utf-8")))
    report["both_package_copies_verified"] = args.inputs_b is not None
    with args.output.open("x", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
        f.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
