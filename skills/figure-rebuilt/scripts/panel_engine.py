"""V0.3 modular multi-evidence engine. All outputs remain review candidates.

Stages: caption AST, region evidence, OCR candidate pool, label/geometry
constraints, typed hierarchy. The previous engine is retained for regression.
"""
from __future__ import annotations
import itertools
import math
import numpy as np
from caption_compiler import compile_caption
from panel_geometry import region_proposals,labelled_layouts,hierarchy,box_iou
from panel_labels import detect_labels

def _pos(b,p):
    w=p[2]-p[0];h=p[3]-p[1]
    return ((b[0]+b[2]-2*p[0])/(2*w),(b[1]+b[3]-2*p[1])/(2*h))

def _compatible(labels):
    for i,a in enumerate(labels):
        for b in labels[i+1:]:
            if box_iou(a["bbox_px"],b["bbox_px"])>.1:return False
    heights=[p["bbox_px"][3]-p["bbox_px"][1] for p in labels]
    return max(heights)<=3*min(heights)

def solve_constraints(image,expected,labels,geometry,max_assignments=32,geometry_strategy="baseline"):
    """Enumerate bounded identity assignments without using panel reading order.

    A missing label, contradictory identity, truncated search, or two
    plausible identity assignments is not resolved by confidence or order.
    """
    groups={name:[p for p in labels if p["label"]==name] for name in sorted(expected)}
    out=dict(status="review_required",missing=[k for k,v in groups.items() if not v],
             candidate_counts={k:len(v) for k,v in groups.items()},assignments=[],
             selected=None,search_truncated=False)
    if geometry_strategy not in ("baseline","anchor"):raise ValueError("unknown geometry strategy")
    limit=26 if geometry_strategy=="anchor" else 8
    if len(groups)<2 or len(groups)>limit or out["missing"]:return out
    total=math.prod(len(v) for v in groups.values())
    if total>max_assignments:
        out["search_truncated"]=True;out["reason"]="identity_search_budget";return out
    feasible=[]
    for combination in itertools.product(*groups.values()):
        if not _compatible(combination):continue
        if geometry_strategy=="anchor":
            from panel_anchor_partition import partition
            g=partition(image,list(combination))
        else:g=labelled_layouts(image,list(combination),geometry)
        record=dict(labels=list(combination),geometry=g)
        idx=len(out["assignments"]);out["assignments"].append(record)
        if g["search_truncated"]:out["search_truncated"]=True
        if g["selected"] is None:continue
        layout=g["layouts"][g["selected"]]
        loc=np.asarray([_pos(p["label_evidence"]["bbox_px"],p["bbox_px"]) for p in layout])
        # Consistency is supporting evidence, not a forced reading order.
        record["relative_label_position_deviation"]=float(np.abs(loc-np.median(loc,axis=0)).mean())
        feasible.append(idx)
    if len(feasible)==1 and (not out["search_truncated"] or
                              (geometry_strategy=="anchor" and total==1)):
        out.update(status="review_priority" if geometry_strategy=="anchor" else "unique_supported_assignment",selected=feasible[0])
    else:out["reason"]="competing_or_unresolved_assignment"
    return out

def analyze(image,caption,labels=None,shared_regions=(),use_ocr=True,expected_labels=None,context="",figure_id=None,label_strategy="baseline",geometry_strategy="baseline"):
    """Compatible result contract with the existing strict benchmark scorer."""
    from panel_relationships import extract_relationships,visual_point_evidence,corroborate_relationships
    im=image.convert("RGB")
    parsed=compile_caption(caption)
    from_caption=set(parsed["expected_labels"])
    expected=set(expected_labels) if expected_labels is not None else from_caption
    if from_caption and expected!=from_caption:raise ValueError("expected labels contradict caption")
    if shared_regions:raise ValueError("manual shared-region hints are not supported by unassisted engine")
    relations=extract_relationships(parsed,context,figure_id)
    geo=region_proposals(im)
    detection=(detect_labels(im,expected,geo,local_budget=12) if labels is None and use_ocr
               else dict(candidates=labels or [],all_observations=labels or [],status="caller_supplied" if labels is not None else "disabled"))
    if label_strategy not in ("baseline","scale-aware","appearance-aware"):
        raise ValueError("unknown label strategy")
    if label_strategy=="scale-aware":
        if labels is not None or expected_labels is not None or not use_ocr:
            raise ValueError("scale-aware mode requires unassisted caption-driven OCR")
        from panel_scale_labels import detect_scale_aware
        detection=detect_scale_aware(im,expected,geo,baseline=detection,local_budget=12)
    if label_strategy=="appearance-aware":
        if labels is not None or expected_labels is not None or not use_ocr:
            raise ValueError("appearance-aware mode requires unassisted caption-driven OCR")
        from panel_appearance_labels import review_appearance_aware
        appearance=review_appearance_aware(im,expected,geo,baseline=detection)
        priorities=[]
        for v in appearance["priorities"]:
            q=dict(v);b=q["bbox_px"]
            q["projected_bbox_px"]=b
            q["bbox_px"]=[max(0,math.floor(b[0])),max(0,math.floor(b[1])),
                          min(im.width,math.ceil(b[2])),min(im.height,math.ceil(b[3]))]
            priorities.append(q)
        detection=dict(candidates=priorities,baseline=detection,appearance=appearance,
                       candidate_pool=appearance["pool"],status="review_required")
    solution=solve_constraints(im,expected,detection["candidates"],geo,geometry_strategy=geometry_strategy)
    result=dict(schema_version="0.3-modular",status="review_required",downstream_eligible=False,
                expected_labels=sorted(expected),expected_source="caller_hint" if expected_labels is not None or labels is not None else "caption",
                image_size_px=list(im.size),caption_evidence=parsed,labels=detection["candidates"],
                ocr_evidence=detection,region_evidence=geo,constraint_solution=solution,
                layouts=[],shared_regions=[],frame_strips=[],review_reasons=[],
                relationship_candidates=relations,relationship_status="review_required" if relations else "not_applicable")
    if geometry_strategy=="anchor":
        result["geometry_strategy"]="anchor"
        result["review_reasons"].append("experimental_anchor_geometry_requires_independent_validation")
    if label_strategy!="baseline":
        result["label_strategy"]=label_strategy
        result["review_reasons"].append("experimental_label_evidence_requires_independent_validation")
    if parsed["status"]!="explicit_clause_candidates":
        result["review_reasons"].append("caption_association_ambiguous")
    if solution["missing"]:result["review_reasons"].append("missing_label_identities")
    if solution["search_truncated"]:result["review_reasons"].append("constraint_search_truncated")
    if solution["selected"] is None:
        result["review_reasons"].append("no_unique_supported_assignment")
        shared=[h["region"] for a in solution["assignments"] for h in a["geometry"]["shared_hypotheses"]]
        result["region_hierarchy"]=hierarchy(im.size,[],shared,[],geo["structural_cores"],[])
        return result
    record=solution["assignments"][solution["selected"]];g=record["geometry"]
    layout=g["layouts"][g["selected"]]
    result["labels"]=record["labels"]
    for p in layout:
        p["caption_clause"]=parsed["clauses"].get(p["label"])
        p["association_status"]="candidate" if p["caption_clause"] else "unresolved"
    result["layouts"]=[layout];result["frame_strips"]=g["frame_strips"]
    if g.get("preferred_shared_hypothesis") is not None:
        result["shared_regions"]=[g["shared_hypotheses"][g["preferred_shared_hypothesis"]]["region"]]
    if any(p.get("unassigned_fragments") for p in layout):
        result["review_reasons"].append("detached_boundary_fragments_require_review")
    if g["shared_hypotheses"]:
        result["review_reasons"].append("shared_region_hypothesis_requires_review")
    template_only=any(v.get("source")=="coherent_local_glyph_templates" for v in record["labels"])
    if template_only:
        result["review_reasons"].append("template_only_label_requires_independent_corroboration")
    # A single local-window reading is useful discovery evidence, but has
    # neither an independently localized token nor repeated recognition.
    # Keep its layout for review; do not elevate a crop-dependent guess.
    local_sources={"local_contrast","local_bright_glyph","local_detached_strip","padded_gutter_corner"}
    weak_local=[]
    for v in record["labels"]:
        if v.get("source") not in local_sources:continue
        observations=v.get("observations",[])
        sources={(o.get("source"),o.get("scale")) for o in observations}
        if not any(o.get("source")=="global_ocr" for o in observations) and len(sources)<2:
            weak_local.append(v["label"])
    if weak_local:
        result["weak_local_labels"]=weak_local
        result["review_reasons"].append("single_local_read_requires_independent_corroboration")
    if geometry_strategy=="baseline" and label_strategy=="baseline" and parsed["status"]=="explicit_clause_candidates" and not g["shared_hypotheses"] and not template_only and not weak_local:
        result["status"]="candidate_requires_independent_review"
    if relations and use_ocr:
        visual=visual_point_evidence(im,[layout],relations)
        result["relationship_visual_evidence"]=visual
        relations=corroborate_relationships(relations,visual)
        result["relationship_candidates"]=relations
    result["region_hierarchy"]=hierarchy(im.size,layout,[h["region"] for h in g["shared_hypotheses"]],
                                         g["frame_strips"],geo["structural_cores"],relations)
    result["review_reasons"].append("scientific_association_not_independently_verified")
    return result

def main():
    import argparse,json,hashlib
    from pathlib import Path
    from PIL import Image
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("image",type=Path);p.add_argument("--caption-file",type=Path,required=True)
    p.add_argument("--context-file",type=Path);p.add_argument("--figure-id")
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--label-strategy",choices=("baseline","scale-aware","appearance-aware"),default="baseline")
    p.add_argument("--geometry-strategy",choices=("baseline","anchor"),default="baseline")
    a=p.parse_args()
    with Image.open(a.image) as im:
        r=analyze(im,a.caption_file.read_text(encoding="utf-8"),
            context=a.context_file.read_text(encoding="utf-8") if a.context_file else "",figure_id=a.figure_id,label_strategy=a.label_strategy,geometry_strategy=a.geometry_strategy)
    r["source_image_sha256"]=hashlib.sha256(a.image.read_bytes()).hexdigest()
    if a.context_file:r["context_sha256"]=hashlib.sha256(a.context_file.read_bytes()).hexdigest()
    with a.output.open("x",encoding="utf-8") as f:json.dump(r,f,ensure_ascii=False,indent=2,allow_nan=False)

if __name__=="__main__":main()
