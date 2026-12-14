"""Literal, evidence-linked inset-to-parent relationship candidates.

Panel labels and point markers are different namespaces. Never infer parent
from panel ordering, image proximity or a matching letter alone.
"""
from __future__ import annotations
import re

INSET=re.compile(
    r"\b(?:amplification|magnification|magnified|enlarged|zoomed|close[- ]up)"
    r"\b[^.;]{0,70}?\b(?:point|region|area)\s+([A-Z])\b",re.I)
FIGURE=re.compile(r"^\s*Fig(?:ure)?\.?\s*([Ss]?\d+)\b",re.I)
# Capital point IDs and lower-case panel IDs are separate evidence namespaces.
REGIONS=r"(?:points?|regions?|areas?)"
GROUP=re.compile(
    REGIONS+r"\s+([A-Z](?:\s*,\s*[A-Z])*(?:\s*,?\s+and\s+[A-Z])?)"
    r"\s+in\s+Fig(?:ure)?\.?\s*([Ss]?\d+)"
    r"\s*\(?([a-z](?!\w)(?:\s*,\s*\(?[a-z](?!\w)\)?)+)\)?"
    r"(?:\s*,?\s*(respectively)\b)?",re.I)
SINGLE=re.compile(
    REGIONS+r"\s+([A-Z])\s+in\s+Fig(?:ure)?\.?\s*([Ss]?\d+)"
    r"\s*\(?([a-z])\)?(?!\w|\s*,\s*\(?[a-z]\b)",re.I)


def extract_relationships(caption_evidence, context="", figure_id=None):
    """Return one record per explicit inset clause, including unresolved ones.

    Context must be original body text. Literal singleton references or a
    'respectively' list are explicit textual evidence; ordinary ordered lists
    support a review-only hypothesis, never an accepted relation.
    """
    caption=caption_evidence.get("caption","")
    clauses=caption_evidence.get("clauses",{})
    m=FIGURE.match(caption)
    inferred=m.group(1).upper() if m else None
    if figure_id is not None and inferred and str(figure_id).upper()!=inferred:
        raise ValueError("figure ID contradicts caption")
    figure=str(figure_id).upper() if figure_id is not None else inferred
    children={}
    for label,clause in clauses.items():
        found=list(INSET.finditer(clause["text"]))
        if len(found)==1:
            children[label]=(found[0].group(1).upper(),clause)
    points={}
    def record(point,parent,match,kind):
        points.setdefault(point.upper(),[]).append(
            dict(parent=parent.lower(),kind=kind,context_span=list(match.span()),
                 context_text=match.group(0)))
    if figure and context:
        grouped=list(GROUP.finditer(context))
        for match in grouped:
            if match.group(2).upper()!=figure:continue
            markers=[x.upper() for x in re.findall(r"\b[A-Z]\b",match.group(1),re.I)]
            parents=[x.lower() for x in re.findall(r"\b[a-z]\b",match.group(3),re.I)]
            if len(markers)!=len(parents) or len(set(markers))!=len(markers) or len(set(parents))!=len(parents):
                continue
            kind="explicit_respectively" if match.group(4) else "ordered_context_hypothesis"
            for point,parent in zip(markers,parents):record(point,parent,match,kind)
        for match in SINGLE.finditer(context):
            if match.group(2).upper()!=figure:continue
            if any(g.start()<=match.start()<g.end() for g in grouped):continue
            record(match.group(1),match.group(3),match,"explicit_singleton")
    out=[]
    for child,(point,clause) in children.items():
        evidence=points.get(point,[])
        parents={e["parent"] for e in evidence}
        row=dict(child=child,parent=None,point_marker=point,
                 relation="magnification_of",caption_clause=clause,
                 context_evidence=evidence,status="unresolved",downstream_eligible=False)
        if not evidence:row["reason"]="no_matching_body_reference"
        elif len(parents)!=1:row["reason"]="conflicting_parent_references"
        else:
            parent=next(iter(parents))
            if parent not in clauses or parent==child or parent in children:
                row["reason"]="parent_missing_self_or_nested"
            else:
                row["parent"]=parent
                explicit=any(e["kind"] in ("explicit_singleton","explicit_respectively") for e in evidence)
                row["status"]="explicit_text_candidate" if explicit else "ordered_context_candidate_requires_review"
                row["reason"]="not_independently_verified" if explicit else "ordered_list_not_explicit_correspondence"
        out.append(row)
    return out


def score_relationships(predicted, gold):
    """Separate relationship score; unresolved and ordered hypotheses reported."""
    target=set()
    for child,parent,raw_marker in gold:
        m=re.fullmatch(r"(?:point\s+)?([A-Z])",raw_marker,re.I)
        if not m:raise ValueError("invalid gold point marker")
        target.add((child,parent,m.group(1).upper()))
    actual={(r["child"],r["parent"],r["point_marker"]) for r in predicted if r["parent"] is not None}
    explicit={(r["child"],r["parent"],r["point_marker"]) for r in predicted
              if r["status"]=="explicit_text_candidate" and r["parent"] is not None}
    corroborated={(r["child"],r["parent"],r["point_marker"]) for r in predicted
                  if r["status"]=="text_and_visual_candidate" and r["parent"] is not None}
    return dict(expected=len(target),correct_candidates=len(actual&target),
                incorrect_candidates=len(actual-target),unresolved=len(target-actual),
                explicit_correct=len(explicit&target),corroborated_correct=len(corroborated&target),
                ordered_only_correct=len((actual-explicit-corroborated)&target),
                passed_explicit_gate=bool(target) and actual==target and explicit==target,
                passed_supported_gate=bool(target) and actual==target and (explicit|corroborated)==target,
                downstream_eligible=False)


def visual_point_evidence(image, layouts, relationships):
    """Recover isolated RED point-marker glyph candidates from original panels.

    Local threshold + connected components + single-character OCR. This is
    deliberately restricted to red annotations; unsupported colors abstain.
    Point marker letters never stand in for the panel label itself.
    """
    import cv2
    import numpy as np
    import pytesseract
    from PIL import Image
    if len(layouts)!=1 or not relationships:return []
    children={r["child"] for r in relationships}
    expected={r["point_marker"] for r in relationships}
    pixels=np.asarray(image.convert("RGB")).astype(np.int16)
    hits=[]
    for panel in layouts[0]:
        if panel["label"] in children:continue
        x,y,x1,y1=panel["bbox_px"]
        crop=pixels[y:y1,x:x1]
        if not crop.size:continue
        red=((crop[:,:,0]>100)&(crop[:,:,0]-crop[:,:,1]>35)&
             (crop[:,:,0]-crop[:,:,2]>30)).astype("uint8")*255
        _,_,stats,_=cv2.connectedComponentsWithStats(red,8)
        candidates=[]
        for xx,yy,w,h,area in stats[1:]:
            if (7<=h<=max(25,.15*red.shape[0]) and .35<=w/h<=1.5
                and .14*w*h<=area<=.92*w*h and w>=5):
                candidates.append(tuple(map(int,(xx,yy,w,h))))
        if len(candidates)>40:
            hits.append(dict(parent=panel["label"],status="too_many_colored_components"))
            continue
        for xx,yy,w,h in candidates:
            pad=max(4,round(h*.23))
            a,b=max(0,xx-pad),max(0,yy-pad)
            c,d=min(red.shape[1],xx+w+pad),min(red.shape[0],yy+h+pad)
            glyph=Image.fromarray(255-red[b:d,a:c])
            scale=max(2,min(8,round(96/h)))
            glyph=glyph.resize((glyph.width*scale,glyph.height*scale),Image.Resampling.NEAREST)
            data=pytesseract.image_to_data(glyph,config=
                "--psm 10 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ",
                output_type=pytesseract.Output.DICT)
            for token,conf in zip(data["text"],data["conf"]):
                if token in expected and float(conf)>=80:
                    hits.append(dict(parent=panel["label"],point_marker=token,
                        bbox_px=[x+xx,y+yy,x+xx+w,y+yy+h],
                        confidence=float(conf),source="red_component_local_ocr",
                        status="visual_candidate"))
    return hits


def corroborate_relationships(relationships, visual):
    """Resolve only source agreement; conflicting visual evidence abstains."""
    out=[]
    for r0 in relationships:
        r=dict(r0)
        hits=[v for v in visual if v.get("point_marker")==r["point_marker"]
              and v.get("status")=="visual_candidate"]
        r["visual_evidence"]=hits
        parents={v["parent"] for v in hits}
        if len(parents)>1 or (r["parent"] is not None and parents
                              and parents!={r["parent"]}):
            r.update(parent=None,status="unresolved",reason="visual_parent_conflict")
        elif (r["parent"] is not None and parents=={r["parent"]} and
              not any(v.get("status")=="too_many_colored_components" for v in visual)):
            r.update(status="text_and_visual_candidate",reason="independent_review_required")
        # No body mapping, no promotion: an isolated colored letter can be
        # another annotation, not necessarily the source of an inset.
        out.append(r)
    return out
