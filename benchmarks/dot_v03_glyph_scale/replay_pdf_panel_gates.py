"""Replay frozen PDF OCR evidence through the same strict development scorer.

No gold or reference boxes are loaded until all three result manifests exist.
Reference boxes are projected from the archived JPEG grid through a documented
registration; this introduces uncertainty and is not independent validation.
"""
from __future__ import annotations
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np
from PIL import Image

root=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(root/"skills/figure-rebuilt/scripts"),str(root/"benchmarks")]
import panel_engine
from evaluate_v03 import score
from panel_character_boxes import refine


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def json_read(path):
    return json.loads(path.read_text())


def json_write(path, value):
    with path.open("x") as f:
        json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


def project(box, matrix):
    l,t,r,b=box
    q=np.array([[l,t,1],[r,t,1],[l,b,1],[r,b,1]]) @ matrix.T
    return [float(q[:,0].min()),float(q[:,1].min()),float(q[:,0].max()),float(q[:,1].max())]


def with_character_boxes(image, detection):
    """Trial only. Preserve evidence category and do not add any identity."""
    result=deepcopy(detection)
    changes=0
    for candidate in result["candidates"]:
        if candidate.get("kind")!="attached" or not candidate.get("word_bbox_px"):
            continue
        new=refine(image,candidate["word_bbox_px"],candidate["text"])
        if new is not None and new!=candidate["bbox_px"]:
            candidate["original_marker_box_px"]=candidate["bbox_px"]
            candidate["bbox_px"]=new
            changes+=1
    return result,changes


def replay(base, output):
    output.mkdir(parents=True,exist_ok=False)
    src=base/"v03-source-comparison"
    manifest=base/"blind-v03-r2/inputs.json"
    source=json_read(manifest)
    align={r["id"]:r for r in json_read(src/"alignment.json")}
    baseline={r["id"]:r["detection"] for r in json_read(src/"highres_unassisted.json")}
    scaled={r["id"]:r["detection"] for r in json_read(base/"v03-dot-glyph-scale/predictions.json")}
    arms={"native":[], "scaled":[], "scaled_plus_char_boxes":[]}
    changes=0
    verified=[]
    for f in source["figures"]:
        id=f["id"]
        a=align[id]
        image_path=src/(f["name"]+"-pdf.png")
        orig=manifest.parent/f["image"]
        if not a["alignment_verified"] or digest(image_path)!=a["pdf_crop_sha256"] or digest(orig)!=f["image_sha256"]:
            raise ValueError(f"unverified source image: {id}")
        verified.append(dict(id=id,pdf_image_sha256=a["pdf_crop_sha256"],
                             jpeg_image_sha256=f["image_sha256"],caption=f["caption"],
                             warp=a["warp"],jpeg_size=a["jpeg_size"],pdf_size=a["pdf_size"]))
        with Image.open(image_path) as image:
            chars,n=with_character_boxes(image,scaled[id])
            changes+=n
            for key,det in zip(arms,(baseline[id],scaled[id],chars)):
                with patch.object(panel_engine,"detect_labels",return_value=deepcopy(det)):
                    result=panel_engine.analyze(image,f["caption"],figure_id=f["figure_id"])
                arms[key].append(dict(id=id,image_sha256=a["pdf_crop_sha256"],
                    caption_sha256=hashlib.sha256(f["caption"].encode()).hexdigest(),result=result))
    src_manifest=output/"replay_inputs.json"
    json_write(src_manifest,verified)
    hashes=digest(src_manifest)
    for key,rows in arms.items():
        json_write(output/(key+"_predictions.json"),dict(
            mode="ocr_only_no_gold_hints",inputs_sha256=hashes,figures=rows))

    old_gold=json_read(manifest.parent/"gold.json")
    if old_gold["inputs_sha256"]!=digest(manifest):
        raise ValueError("old input hash does not match frozen reference")
    original_by_id={r["id"]:r for r in source["figures"]}
    for truth in old_gold["figures"]:
        id=truth["id"]
        a=align[id]
        f=original_by_id[id]
        if (truth["image_sha256"]!=f["image_sha256"] or
                truth["caption_sha256"]!=hashlib.sha256(f["caption"].encode()).hexdigest()):
            raise ValueError(f"reference hash mismatch: {id}")
        matrix=np.diag([a["pdf_size"][0]/a["jpeg_size"][0],
                        a["pdf_size"][1]/a["jpeg_size"][1]]) @ np.array(a["warp"])
        truth["image_sha256"]=a["pdf_crop_sha256"]
        for panel in truth["panels"]:
            for field in ("bbox_px","label_bbox_px"):
                panel[field]=project(panel[field],matrix)
        for region in truth.get("shared_regions",[]):
            region["bbox_px"]=project(region["bbox_px"],matrix)
    old_gold["inputs_sha256"]=hashes
    results=dict(corpus="second already-seen corpus; JPEG references projected to PDF",trial_character_candidate_changes=changes,arms={})
    for key in arms:
        report=score(json_read(output/(key+"_predictions.json")),old_gold)
        results["arms"][key]={k:report[k] for k in ("answerable","correct_candidates","incorrect_candidates","abstained","passed")}
        results["arms"][key]["proposed_figures"]=[(r["id"],r["verdict"]) for r in report["rows"]
                                                   if r["verdict"]!="review_required"]
        json_write(output/(key+"_score.json"),report)
    json_write(output/"summary.json",results)
    print(json.dumps(results,indent=2))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    replay(args.base,args.out)
