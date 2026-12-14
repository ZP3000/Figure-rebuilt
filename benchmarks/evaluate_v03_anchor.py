"""Compare geometry algorithms with identical supplied anchors.

Predict accepts only the image/anchor manifest. Gold panel rectangles and
answerability are read exclusively by score. This is NOT OCR or strict
end-to-end V0.3 acceptance. Candidate rankings are review priorities.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skills/figure-rebuilt/scripts"))
from panel_anchor_partition import partition
from panel_geometry import labelled_layouts,box_iou,contains
from evaluate_v03_modular import layout_metrics

def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def write(path,obj):
    with Path(path).open("x",encoding="utf-8") as f:
        json.dump(obj,f,ensure_ascii=False,indent=2,allow_nan=False)

def keyed(rows):
    result={r["id"]:r for r in rows}
    if len(rows)!=len(result):raise ValueError("duplicate figure id")
    return result

def predict(manifest,output,algorithm):
    manifest=Path(manifest)
    rows=[]
    for f in keyed(read(manifest)["figures"]).values():
        path=manifest.parent/f["image"]
        if sha(path)!=f["image_sha256"]:raise ValueError("image hash mismatch: "+f["id"])
        start=time.monotonic()
        with Image.open(path) as im:
            result=partition(im,f["labels"]) if algorithm=="anchor" else labelled_layouts(im,f["labels"])
        rows.append(dict(id=f["id"],image_sha256=f["image_sha256"],labels=f["labels"],
                         image_size=f["image_size"],seconds=round(time.monotonic()-start,4),result=result))
        print(f["id"],algorithm,"priority",result["selected"],"layouts",len(result["layouts"]),flush=True)
    write(output,dict(mode="manual_anchor_geometry_only",algorithm=algorithm,inputs_sha256=sha(manifest),figures=rows))

def score(predictions,gold,output):
    pred=read(predictions);reference=read(gold)
    if pred["inputs_sha256"]!=reference["inputs_sha256"]:raise ValueError("input manifest mismatch")
    p=keyed(pred["figures"]);g=keyed(reference["figures"])
    if set(p)!=set(g):raise ValueError("figure identity mismatch")
    rows=[]
    for id,f in g.items():
        pr=p[id];r=pr["result"];labels=pr["labels"]
        if pr["image_sha256"]!=f["image_sha256"]:raise ValueError("image mismatch: "+id)
        selected=r["layouts"][r["selected"]] if r["selected"] is not None else None
        expected={v["label"]:v["bbox_px"] for v in labels}
        valid=None
        if selected is not None:
            boxes={q["label"]:q["bbox_px"] for q in selected};W,H=pr["image_size"]
            valid=(len(selected)==len(boxes) and set(boxes)==set(expected)
                and all(contains([0,0,W,H],b) and contains(b,expected[l]) for l,b in boxes.items())
                and all(box_iou(a,b)==0 for i,a in enumerate(boxes.values()) for b in list(boxes.values())[i+1:]))
        row=dict(id=id,answerable=f["answerable"],valid_disjoint_label_cover=valid,
                 priority_present=selected is not None,states=r.get("states"),seconds=pr["seconds"],
                 candidate_count=len(r["layouts"]),search_truncated=r["search_truncated"],
                 status=r.get("status","legacy_geometry"),selected_iou=None,content_iou=None,best_iou=None)
        if f["answerable"]:
            values=[layout_metrics(l,f) for l in r["layouts"]]
            extra=[layout_metrics(l,f) for h in r["shared_hypotheses"] for l in h["layouts"]]
            row.update(best_iou=max(values+extra or [0.]),selected_iou=layout_metrics(selected,f) if selected is not None else None)
            if selected is not None and all("content_bbox_px" in v for v in selected):
                row["content_iou"]=layout_metrics([dict(v,bbox_px=v["content_bbox_px"]) for v in selected],f)
        ok=bool(f["answerable"] and valid and (row["selected_iou"] or 0)>=.90)
        row["verdict"]=("correct_priority" if ok else "incorrect_priority" if selected is not None else "abstain")
        if not f["answerable"]:row["verdict"]="negative_rejected" if selected is None else "negative_incorrect_split"
        rows.append(row)
    positives=[v for v in rows if v["answerable"]];negatives=[v for v in rows if not v["answerable"]]
    correct=sum(v["verdict"]=="correct_priority" for v in positives)
    wrong=sum(v["verdict"]=="incorrect_priority" for v in positives)
    wrong_negative=sum(v["verdict"]=="negative_incorrect_split" for v in negatives)
    result=dict(algorithm=pred["algorithm"],mode=pred["mode"],answerable=len(positives),
                correct_priority=correct,incorrect_priority=wrong,abstained_positive=len(positives)-correct-wrong,
                candidate_coverage=sum((v["best_iou"] or 0)>=.90 for v in positives),
                negative_controls=len(negatives),negative_incorrect_splits=wrong_negative,
                correct_coverage=correct/max(1,len(positives)),
                geometry_review_gate=(bool(positives) and correct/len(positives)>=.8 and wrong==0 and wrong_negative==0),
                full_v03_acceptance=False,rows=rows)
    write(output,result)
    print(json.dumps({k:v for k,v in result.items() if k!="rows"},indent=2))

def main():
    a=argparse.ArgumentParser(description=__doc__);sub=a.add_subparsers(dest="cmd",required=True)
    p=sub.add_parser("predict");p.add_argument("manifest",type=Path);p.add_argument("output",type=Path);p.add_argument("--algorithm",choices=("anchor","legacy"),required=True)
    s=sub.add_parser("score");s.add_argument("predictions",type=Path);s.add_argument("gold",type=Path);s.add_argument("output",type=Path)
    x=a.parse_args()
    if x.cmd=="predict":predict(x.manifest,x.output,x.algorithm)
    else:score(x.predictions,x.gold,x.output)
if __name__=="__main__":main()
