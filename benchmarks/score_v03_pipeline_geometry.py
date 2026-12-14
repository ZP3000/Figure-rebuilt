"""Score saved V0.3 predictions against existing historical geometry references.

This is a development regression, not a new independent holdout. No
reference labels or panel rectangles enter prediction. Preserve .90 IoU,
shared-region exclusions, and negative-control rejection. No semantic
accuracy or V0.4 eligibility is implied.
"""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skills/figure-rebuilt/scripts"))
from evaluate_v03_modular import layout_metrics
from panel_geometry import box_iou
from semantic_schema import digest

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("audit_directory",type=Path)
    p.add_argument("corpora",nargs="+",type=Path)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    audit=json.loads((a.audit_directory/"audit.json").read_text())
    predictions={}
    for row in audit["rows"]:
        if not row["valid"]:continue
        raw=(a.audit_directory/row["file"]).read_bytes()
        if digest(raw)!=row["sha256"]:raise ValueError("prediction changed")
        predictions[row["id"]]=json.loads(raw)
    out=[]
    for root in a.corpora:
        truth=json.loads((root/"gold.json").read_text())
        if truth["inputs_sha256"]!=digest((root/"inputs.json").read_bytes()):
            raise ValueError("gold input manifest mismatch")
        rows=[]
        for f in truth["figures"]:
            r=predictions[f["id"]];p=r["geometry"];lay=p["layouts"]
            if f["image_sha256"]!=r["image_sha256"]:raise ValueError("image changed")
            score=layout_metrics(lay[0],f) if f["answerable"] and len(lay)==1 else None
            state=("correct" if score>=.9 else "incorrect") if score is not None else (
                "abstain" if f["answerable"] else "negative_split" if lay else "negative_reject")
            rows.append(dict(id=f["id"],answerable=f["answerable"],state=state,min_iou=score,
                labels=len(p["labels"]),label_spatial_matches=sum(any(v["label"]==t["label"] and
                box_iou(v["bbox_px"],t["label_bbox_px"])>=.5 for v in p["labels"])
                for t in f["panels"]) if f["answerable"] else None))
        pos=[r for r in rows if r["answerable"]]
        out.append(dict(corpus=root.name,answerable=len(pos),correct=sum(r["state"]=="correct" for r in pos),
                        incorrect=sum(r["state"]=="incorrect" for r in pos),
                        abstentions=sum(r["state"]=="abstain" for r in pos),
                        negative_splits=sum(r["state"]=="negative_split" for r in rows),
                        negatives=sum(not r["answerable"] for r in rows),rows=rows))
    with a.output.open("x") as f:
        json.dump(dict(mode="historical_development_geometry_replay_only",
                       full_v03_accepted=False,rows=out),f,indent=2)
if __name__=="__main__":main()
