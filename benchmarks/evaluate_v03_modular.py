"""V0.3 modular benchmark: unassisted prediction and separate diagnostics.

The existing strict score is unchanged. Oracle geometry receives human labels
ONLY after prediction, for stage localization, never for detector inference.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import sys
from pathlib import Path
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skills/figure-rebuilt/scripts"))
from panel_engine import analyze
from panel_geometry import labelled_layouts
from evaluate_v03 import read,write,score,iou,normalize,unique_rows
from pdf_evidence import sha256_file

def predict(inputs,output,label_strategy="baseline"):
    inputs=Path(inputs);manifest=read(inputs)
    rows=[]
    for id,row in unique_rows(manifest["figures"]).items():
        path=inputs.parent/row["image"]
        if sha256_file(path)!=row["image_sha256"]:raise ValueError("image hash mismatch: "+id)
        caption=row["caption"];context=row.get("context","")
        ch=hashlib.sha256(context.encode()).hexdigest() if context else None
        if context and ch!=row.get("context_sha256"):raise ValueError("context hash mismatch: "+id)
        with Image.open(path) as im:
            result=analyze(im,caption,context=context,figure_id=row.get("figure_id"),label_strategy=label_strategy)
        rec=dict(id=id,image_sha256=row["image_sha256"],
                 caption_sha256=hashlib.sha256(caption.encode()).hexdigest(),result=result)
        if ch:rec["context_sha256"]=ch
        rows.append(rec)
        print(id,result["status"],flush=True)
    write(output,dict(schema_version="0.3-modular",mode="ocr_only_no_gold_hints",label_strategy=label_strategy,
                      inputs_sha256=sha256_file(inputs),figures=rows))

def layout_metrics(layout,truth):
    expected={p["label"]:p for p in truth["panels"]}
    actual={p["label"]:p for p in layout}
    if len(actual)!=len(layout) or set(actual)!=set(expected):return 0.
    values=[iou(actual[k]["bbox_px"],v["bbox_px"]) for k,v in expected.items()]
    # Shared regions remain outside the individual panel assignment.
    for r in truth.get("shared_regions",[]):
        a=r["bbox_px"];area=(a[2]-a[0])*(a[3]-a[1])
        if area<=0:raise ValueError("empty shared gold rectangle")
        for p in layout:
            b=p["bbox_px"]
            f=max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))/area
            if f>.05:return 0.
    return min(values) if values else 0.

def stage_row(pred,truth,oracle=None):
    r=pred["result"];targets=truth["panels"]
    candidates=r.get("ocr_evidence",{}).get("candidates",[])
    parsed=r["caption_evidence"];clauses=parsed["clauses"]
    expected=set(p["label"] for p in targets)
    # Each candidate retains its source and actual box. Do not award
    # positionless identity recall as spatial label recognition.
    per=[]
    for p in targets:
        label=p["label"];c=clauses.get(label)
        scope=truth.get("semantic_groups",{}).get(label)
        scope_ok=not scope or (c is not None and scope in c.get("shared_scope",""))
        text_ok=bool(c and p["caption_text"] is not None and
                     normalize(c["text"])==normalize(p["caption_text"]) and scope_ok)
        spatial=max([iou(v["bbox_px"],p["label_bbox_px"]) for v in candidates
                     if v["label"]==label] or [0.])
        identity=any(v["label"]==label for v in candidates)
        per.append(dict(label=label,caption_match=text_ok,scope_match=scope_ok,
                        label_identity_present=identity,label_best_iou=round(spatial,4),
                        label_spatial_match=spatial>=.5))
    good_hits=sum(any(v["label"]==p["label"] and iou(v["bbox_px"],p["label_bbox_px"])>=.5
                      for p in targets) for v in candidates)
    assignments=r.get("constraint_solution",{}).get("assignments",[])
    detected_layouts=[layout for a in assignments for layout in a["geometry"]["layouts"]]
    shared_layouts=[layout for a in assignments for h in a["geometry"]["shared_hypotheses"]
                    for layout in h["layouts"]]
    row=dict(id=pred["id"],answerable=truth["answerable"],panels=per,
             caption_full_match=bool(targets) and all(v["caption_match"] for v in per),
             candidate_label_identity_recall=sum(v["label_identity_present"] for v in per)/max(1,len(per)),
             candidate_label_spatial_recall=sum(v["label_spatial_match"] for v in per)/max(1,len(per)),
             label_candidate_count=len(candidates),spatially_supported_label_candidates=good_hits,
             detected_geometry_best_min_iou=round(max([layout_metrics(l,truth) for l in detected_layouts]or[0.]),4),
             detected_shared_hypothesis_best_min_iou=round(max([layout_metrics(l,truth) for l in shared_layouts]or[0.]),4),
             selected_geometry_min_iou=round(layout_metrics(r["layouts"][0],truth),4) if len(r["layouts"])==1 else None,
             status=r["status"],reasons=r["review_reasons"])
    if oracle is not None:
        values=[layout_metrics(l,truth) for l in oracle["layouts"]]
        shared=[layout_metrics(l,truth) for h in oracle["shared_hypotheses"] for l in h["layouts"]]
        row["oracle_geometry"]=dict(candidate_count=len(values),best_min_iou=round(max(values or [0.]),4),
            selected_min_iou=round(values[oracle["selected"]],4) if oracle["selected"] is not None else None,
            shared_hypothesis_best_min_iou=round(max(shared or [0.]),4),
            truncated=oracle["search_truncated"])
    return row

def diagnostics(inputs,predictions,gold,output,run_oracle=True):
    inputs=Path(inputs);pred=read(predictions);truth=read(gold)
    strict=score(pred,truth)
    if pred["inputs_sha256"]!=sha256_file(inputs):raise ValueError("manifest changed")
    p=unique_rows(pred["figures"]);g=unique_rows(truth["figures"])
    rows=[]
    for id,src in unique_rows(read(inputs)["figures"]).items():
        oracle=None
        if run_oracle and g[id]["answerable"]:
            path=inputs.parent/src["image"]
            if sha256_file(path)!=src["image_sha256"]:raise ValueError("image changed")
            labels=[dict(label=v["label"],bbox_px=v["label_bbox_px"],source="gold_oracle_diagnostic")
                    for v in g[id]["panels"]]
            with Image.open(path) as im:oracle=labelled_layouts(im,labels)
        row=stage_row(p[id],g[id],oracle);rows.append(row)
    positives=[r for r in rows if r["answerable"]]
    pp=[p for r in positives for p in r["panels"]]
    n=len(pp);N=len(positives)
    summary=dict(answerable_figures=N,answerable_panels=n,
        caption_correct_panels=sum(p["caption_match"] for p in pp),
        caption_complete_figures=sum(r["caption_full_match"] for r in positives),
        label_identity_present_panels=sum(p["label_identity_present"] for p in pp),
        label_spatial_match_panels=sum(p["label_spatial_match"] for p in pp),
        label_candidate_count=sum(r["label_candidate_count"] for r in positives),
        spatially_supported_label_candidates=sum(r["spatially_supported_label_candidates"] for r in positives),
        detected_geometry_candidate_figures=sum(r["detected_geometry_best_min_iou"]>=.9 for r in positives),
        detected_geometry_or_shared_candidate_figures=sum(max(r["detected_geometry_best_min_iou"],r["detected_shared_hypothesis_best_min_iou"])>=.9 for r in positives),
        selected_geometry_figures=sum((r["selected_geometry_min_iou"] or 0)>=.9 for r in positives))
    if run_oracle:
        summary.update(oracle_geometry_candidate_figures=sum(r["oracle_geometry"]["best_min_iou"]>=.9 for r in positives),
            oracle_geometry_or_shared_candidate_figures=sum(max(r["oracle_geometry"]["best_min_iou"],r["oracle_geometry"]["shared_hypothesis_best_min_iou"])>=.9 for r in positives),
            oracle_selected_geometry_figures=sum((r["oracle_geometry"]["selected_min_iou"]or 0)>=.9 for r in positives))
    result=dict(strict_gate=strict,module_summary=summary,rows=rows,
                diagnostic_only=True,oracle_not_used_in_prediction=run_oracle)
    write(output,result)
    print(json.dumps(dict(strict={k:v for k,v in strict.items() if k!="rows"},module_summary=summary),indent=2))
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__);sp=p.add_subparsers(dest="mode",required=True)
    a=sp.add_parser("predict");a.add_argument("--inputs",type=Path,required=True);a.add_argument("--output",type=Path,required=True);a.add_argument("--label-strategy",choices=("baseline","scale-aware"),default="baseline")
    b=sp.add_parser("diagnose");b.add_argument("--inputs",type=Path,required=True);b.add_argument("--predictions",type=Path,required=True);b.add_argument("--gold",type=Path,required=True);b.add_argument("--output",type=Path,required=True);b.add_argument("--no-oracle",action="store_true")
    args=p.parse_args()
    if args.mode=="predict":predict(args.inputs,args.output,args.label_strategy)
    else:
        r=diagnostics(args.inputs,args.predictions,args.gold,args.output,not args.no_oracle)
        sys.exit(0 if r["strict_gate"]["passed"] else 1)
if __name__=="__main__":main()
