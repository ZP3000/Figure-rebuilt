"""Oracle-anchor geometry benchmark. Never use panel gold in partition().
The oracle supplies label identity and bounds only; this is not OCR or scientific acceptance.
"""
import argparse,hashlib,json,sys,time
from pathlib import Path
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"skills/figure-rebuilt/scripts"),str(ROOT/"benchmarks")]
from panel_anchor_partition import partition,partition_with_edge_repair
from panel_geometry import labelled_layouts
from evaluate_v03_modular import layout_metrics

def load(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def predict(corpus,output,method):
    m=load(corpus/"inputs.json");g=load(corpus/"gold.json")
    assert sha(corpus/"inputs.json")==g["inputs_sha256"]
    byid={x["id"]:x for x in g["figures"]}
    rows=[]
    for f in m["figures"]:
        t=byid[f["id"]]
        if not t["answerable"]:continue
        path=corpus/f["image"]
        assert sha(path)==f["image_sha256"]==t["image_sha256"]
        labels=[dict(label=p["label"],bbox_px=p["label_bbox_px"],source="oracle_geometry_only") for p in t["panels"]]
        start=time.perf_counter()
        with Image.open(path) as im:
            result=partition_with_edge_repair(im,labels) if method=="anchor-repair" else partition(im,labels,edge_aware=method=="anchor-edge") if method in ("anchor","anchor-edge") else labelled_layouts(im,labels)
        rows.append(dict(id=f["id"],name=f["name"],seconds=round(time.perf_counter()-start,3),result=result))
        print(f["name"],"layouts",len(result["layouts"]),"selected",result["selected"],flush=True)
    with output.open("x") as o:json.dump(dict(method=method,inputs_sha256=sha(corpus/"inputs.json"),gold_sha256=sha(corpus/"gold.json"),rows=rows),o,indent=2)

def score(corpus,pred,output):
    g=load(corpus/"gold.json");r=load(pred)
    assert r["inputs_sha256"]==sha(corpus/"inputs.json")
    assert r["gold_sha256"]==sha(corpus/"gold.json")
    targets={x["id"]:x for x in g["figures"] if x["answerable"]}
    assert len(r["rows"])==len(targets) and {x["id"] for x in r["rows"]}==set(targets)
    rows=[]
    for v in r["rows"]:
        x=v["result"];t=targets[v["id"]]
        i=x["selected"]
        values=[layout_metrics(l,t) for l in x["layouts"]]
        shared=[layout_metrics(l,t) for h in x.get("shared_hypotheses",[]) for l in h["layouts"]]
        selected=values[i] if i is not None else None
        audit=x.get("content_audit") or {}
        rows.append(dict(id=v["id"],name=v["name"],selected_min_iou=selected,best_min_iou=max(values+shared+[0.]),layout_count=len(values),seconds=v["seconds"],truncated=x["search_truncated"],
                         content_audit=audit,beam_pruned=x.get("beam_pruned"),preferred_shared=x.get("preferred_shared_hypothesis")))
    summary=dict(method=r["method"],figures=len(rows),correct_review_priorities=sum((v["selected_min_iou"] or 0)>=.9 for v in rows),incorrect_review_priorities=sum(v["selected_min_iou"] is not None and v["selected_min_iou"]<.9 for v in rows),abstentions=sum(v["selected_min_iou"] is None for v in rows),correct_candidate_figures=sum(v["best_min_iou"]>=.9 for v in rows),total_seconds=round(sum(v["seconds"] for v in rows),3),scientific_acceptance=False,rows=rows)
    with output.open("x") as o:json.dump(summary,o,indent=2)
    print({k:v for k,v in summary.items() if k!="rows"})
    return summary
if __name__=="__main__":
    a=argparse.ArgumentParser();sp=a.add_subparsers(dest="mode",required=True)
    b=sp.add_parser("predict");b.add_argument("corpus",type=Path);b.add_argument("output",type=Path);b.add_argument("--method",choices=("anchor","anchor-edge","anchor-repair","legacy"),default="anchor")
    b=sp.add_parser("score");b.add_argument("corpus",type=Path);b.add_argument("prediction",type=Path);b.add_argument("output",type=Path)
    q=a.parse_args()
    if q.mode=="predict":predict(q.corpus,q.output,q.method)
    else:score(q.corpus,q.prediction,q.output)
