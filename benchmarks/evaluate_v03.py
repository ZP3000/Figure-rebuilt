"""Blind V0.3 panel benchmark: predict before opening human annotations.

Inputs and gold are separate. No label boxes, panel count hints, shared
regions or gold text spans are passed to the detector.
"""
from __future__ import annotations
import argparse
import json
import re
import hashlib
import sys
from pathlib import Path
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skills/figure-rebuilt/scripts"))
from panel_layout import analyze, caption_clauses
from caption_compiler import compile_caption
from panel_relationships import score_relationships
from pdf_evidence import sha256_file


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path,data):
    with Path(path).open("x",encoding="utf-8") as f:
        json.dump(data,f,ensure_ascii=False,indent=2,allow_nan=False)


def unique_rows(rows):
    result={}
    for row in rows:
        if row["id"] in result:raise ValueError("duplicate figure ID")
        result[row["id"]]=row
    return result


def predict(inputs,output):
    inputs=Path(inputs)
    items=unique_rows(read(inputs)["figures"])
    if not items:raise ValueError("empty input corpus")
    results=[]
    for id,row in items.items():
        image=inputs.parent/row["image"]
        if sha256_file(image)!=row["image_sha256"]:
            raise ValueError("image hash mismatch: "+id)
        caption=row["caption"]
        context=row.get("context","")
        context_hash=hashlib.sha256(context.encode("utf-8")).hexdigest() if context else None
        if context and context_hash!=row.get("context_sha256"):
            raise ValueError("body context hash mismatch: "+id)
        with Image.open(image) as im:
            r=analyze(im,caption,use_ocr=True,context=context,figure_id=row.get("figure_id"))
        result=dict(id=id,image_sha256=row["image_sha256"],
            caption_sha256=hashlib.sha256(caption.encode("utf-8")).hexdigest(),result=r)
        if context:result["context_sha256"]=context_hash
        results.append(result)
    write(output,dict(schema_version="0.3",mode="ocr_only_no_gold_hints",
                      inputs_sha256=sha256_file(inputs),figures=results))


def iou(a,b):
    area=lambda q:max(0,q[2]-q[0])*max(0,q[3]-q[1])
    inter=area([max(a[0],b[0]),max(a[1],b[1]),min(a[2],b[2]),min(a[3],b[3])])
    denom=area(a)+area(b)-inter
    return inter/denom if denom else 0.


def normalize(s):
    # Preserve case, chemical symbols, numbers and punctuation.
    return re.sub(r"\s+"," ",s).strip()


def same_source_clause(actual, source):
    """Validate the published span, not just the detector's separate text field."""
    if not isinstance(actual, dict) or not source:
        return False
    for key in ("marker_span", "clause_span"):
        span=actual.get(key)
        if (not isinstance(span,list) or len(span)!=2
                or any(type(v) is not int for v in span) or span!=source[key]):
            return False
    text=actual.get("text")
    return (isinstance(text,str) and normalize(text)==normalize(source["text"])
            and actual.get("shared_scope")==source.get("shared_scope"))


def scope_matches(clause, reference):
    if reference is None:
        return True
    if not isinstance(reference,str) or not normalize(reference):
        raise ValueError("invalid gold semantic scope")
    source=clause.get("shared_scope") if isinstance(clause,dict) else None
    return bool(isinstance(source,str) and re.search(
        r"(?<![\w–—-])"+re.escape(normalize(reference))+r"(?![\w–—-])",normalize(source)))


def score(predictions,gold,min_coverage=.80,min_iou=.90):
    if predictions["mode"]!="ocr_only_no_gold_hints":
        raise ValueError("not an unassisted prediction manifest")
    if predictions["inputs_sha256"]!=gold["inputs_sha256"]:
        raise ValueError("input manifest hash mismatch")
    p=unique_rows(predictions["figures"]);g=unique_rows(gold["figures"])
    if not g or set(p)!=set(g):raise ValueError("figure ID set mismatch or empty gold")
    rows=[];correct=wrong=abstained=answerable=0
    relation_scores=[]
    require_relations=bool(gold.get("relationship_gate_required",False))
    for id,truth in g.items():
        row=p[id];r=row["result"]
        for key in ("image_sha256","caption_sha256"):
            if row[key]!=truth[key]:raise ValueError("hash mismatch: "+id+" "+key)
        caption=r.get("caption_evidence",{}).get("caption")
        if not isinstance(caption,str) or hashlib.sha256(caption.encode("utf-8")).hexdigest()!=row["caption_sha256"]:
            raise ValueError("literal caption checksum mismatch: "+id)
        if r.get("downstream_eligible") is not False:
            raise ValueError("unverified association marked eligible")
        if r.get("expected_source")!="caption":
            raise ValueError("external label hints in prediction")
        available=truth.get("answerable")
        if type(available) is not bool:
            raise ValueError("gold answerability must be a boolean: "+id)
        target={v["label"]:v for v in truth["panels"]}
        if len(target)!=len(truth["panels"]) or (available and len(target)<2):
            raise ValueError("invalid gold panel set: "+id)
        answerable+=int(available)
        proposed=r["status"]=="candidate_requires_independent_review" and len(r["layouts"])==1
        details=[];shared_intrusions=[]
        if not proposed:
            abstained+=1;verdict="review_required"
        else:
            predicted={v["label"]:v for v in r["layouts"][0]}
            ok=available and set(predicted)==set(target) and len(predicted)==len(r["layouts"][0])
            # A shared legend or shared title must not silently enter any
            # panel crop. Gold shared regions are independent of predictions.
            shared_intrusions=[]
            for shared in truth.get("shared_regions",[]):
                a=shared["bbox_px"]
                area=(a[2]-a[0])*(a[3]-a[1])
                if area<=0:raise ValueError("invalid gold shared region")
                for label,v in predicted.items():
                    b=v["bbox_px"]
                    fraction=max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))/area
                    if fraction>.05:
                        shared_intrusions.append(dict(label=label,role=shared.get("role"),
                                                      fraction=round(fraction,4)))
            ok=ok and not shared_intrusions
            parser=compile_caption if predictions.get("schema_version")=="0.3-modular" else caption_clauses
            source_clauses=parser(caption)["clauses"]
            for label,t in target.items():
                v=predicted.get(label)
                overlap=iou(v["bbox_px"],t["bbox_px"]) if v else 0.
                label_overlap=iou(v["label_evidence"]["bbox_px"],t["label_bbox_px"]) if v else 0.
                c=v.get("caption_clause") if v else None
                # Reconstruct the association from the checksummed original.
                # This also handles both legacy delimiter spans and modular scopes.
                match=(same_source_clause(c,source_clauses.get(label))
                       and normalize(c["text"])==normalize(t["caption_text"])
                       and scope_matches(c,truth.get("semantic_groups",{}).get(label)))
                passed=overlap>=min_iou and label_overlap>=.5 and match
                ok=ok and passed
                details.append(dict(label=label,iou=round(overlap,4),
                                    label_iou=round(label_overlap,4),
                                    caption_match=match,passed=passed))
            if ok:correct+=1;verdict="correct_candidate"
            else:wrong+=1;verdict="incorrect_candidate"
        item=dict(id=id,answerable=available,verdict=verdict,panels=details,
                  shared_intrusions=shared_intrusions,reasons=r.get("review_reasons",[]))
        if truth.get("relationships"):
            if truth.get("context_sha256") and row.get("context_sha256")!=truth["context_sha256"]:
                raise ValueError("body context hash mismatch against gold: "+id)
            if require_relations and not truth.get("context_sha256"):
                raise ValueError("relationship gate requires frozen body context: "+id)
            # Relationships are scored only for an unambiguous panel layout;
            # a correct body mapping cannot rescue a failed geometry proposal.
            relations=r.get("relationship_candidates",[]) if proposed else []
            rel=score_relationships(relations,truth["relationships"])
            item["relationship_score"]=rel
            relation_scores.append(rel)
        rows.append(item)
    coverage=correct/answerable if answerable else 0.
    panel_passed=answerable>0 and wrong==0 and coverage>=min_coverage
    relationship_passed=bool(relation_scores) and all(r["passed_supported_gate"] for r in relation_scores)
    return dict(passed=panel_passed and (not require_relations or relationship_passed),
                panel_gate_passed=panel_passed,relationship_gate_required=require_relations,
                relationship_gate_passed=relationship_passed,
                gate=dict(min_correct_coverage=min_coverage,min_panel_iou=min_iou,
                          min_label_iou=.5,max_incorrect_candidates=0),
                figures=len(g),answerable=answerable,correct_candidates=correct,
                incorrect_candidates=wrong,abstained=abstained,correct_coverage=coverage,
                rows=rows)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sp=p.add_subparsers(dest="mode",required=True)
    a=sp.add_parser("predict");a.add_argument("--inputs",type=Path,required=True);a.add_argument("--output",type=Path,required=True)
    b=sp.add_parser("score");b.add_argument("--predictions",type=Path,required=True);b.add_argument("--gold",type=Path,required=True);b.add_argument("--output",type=Path,required=True)
    arg=p.parse_args()
    if arg.mode=="predict":predict(arg.inputs,arg.output)
    else:
        result=score(read(arg.predictions),read(arg.gold));write(arg.output,result)
        print(json.dumps(result,ensure_ascii=False,indent=2))
        sys.exit(0 if result["passed"] else 1)


if __name__=="__main__":main()
