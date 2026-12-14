"""Evaluate pinned PDFs against manually reviewed figure/caption annotations."""
import argparse
import json
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skills/figure-rebuilt/scripts"))
from figure_inventory import inventory
from pdf_evidence import sha256_file


def iou(a,b):
    area=lambda q:max(0,q[2]-q[0])*max(0,q[3]-q[1])
    inter=area([max(a[0],b[0]),max(a[1],b[1]),min(a[2],b[2]),min(a[3],b[3])])
    return inter/(area(a)+area(b)-inter)


def evaluate(corpus, baseline=False):
    gold=json.loads((ROOT/"benchmarks/v02_annotations.json").read_text())
    rows=[];missed=wrong=0
    for paper in gold["papers"]:
        name=paper["name"];source=corpus/(name+".pdf")
        if sha256_file(source)!=paper["sha256"]:
            raise ValueError("PDF hash mismatch: "+name)
        if baseline:
            filename="1706.03762.inventory.v2.json" if name=="1706.03762" else "plos.baseline.json"
            result=json.loads((corpus/filename).read_text())
            if result["source_sha256"]!=paper["sha256"]:
                raise ValueError("baseline hash mismatch")
        else:
            result=inventory(source)
        known={(f[0],f[1]) for f in paper["figures"]}
        predicted={}
        for f in result["figures"]:
            key=(f["figure_id"],f["page"])
            if key in predicted or key not in known:wrong+=1
            predicted[key]=f
        for fig,page,target in paper["figures"]:
            f=predicted.get((fig,page),{})
            proposals=f.get("geometry",{}).get("proposals",[])
            actual=proposals[0]["bbox_pt"] if proposals else None
            score=iou(actual,target) if actual else 0
            edge=max(abs(a-b) for a,b in zip(actual,target)) if actual else None
            if actual is None:missed+=1
            # A disjoint region is an incorrect image-caption pairing.
            elif score==0:wrong+=1
            rows.append(dict(paper=name,figure=fig,page=page,expected=target,actual=actual,
                             iou=round(score,4),max_edge_error_pt=round(edge,3) if edge is not None else None,
                             passed=actual is not None and score>=gold["criterion"]["min_iou"]
                             and edge<=gold["criterion"]["max_edge_error_pt"]))
    return dict(passed=not missed and not wrong and all(r["passed"] for r in rows),
                missed=missed,false_or_mismatched=wrong,total=len(rows),
                passed_regions=sum(r["passed"] for r in rows),rows=rows)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus",type=Path,required=True)
    parser.add_argument("--baseline",action="store_true")
    a=parser.parse_args()
    r=evaluate(a.corpus,a.baseline);print(json.dumps(r,indent=2))
    sys.exit(0 if r["passed"] else 1)
