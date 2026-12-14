"""V0.3 conservative labelled panel proposals and caption evidence.

No LLM. Pixel coordinates are half-open. The original image is immutable.
No output of this module is an accepted scientific association.
"""
from __future__ import annotations
import argparse
import json
import re
from pathlib import Path
import numpy as np
from PIL import Image
from panel_split import bounds

LABEL = re.compile(r"\(([a-z])\)", re.I)
BARE_LABEL = re.compile(r"^\s*(?:\(([a-z])\)|([A-Z]))\s*$")


def caption_clauses(caption):
    """Map explicitly delimited prefix/suffix markers; retain source spans.

    Grouped labels, duplicate labels, mixed grammar and ambiguous punctuation
    require review. Never assign text using spatial order.
    """
    matches=list(LABEL.finditer(caption))
    out={"caption":caption,"clauses":{},"common_prefix":"","status":"review_required"}
    if re.search(r"\([a-z]\s*[,–—-]\s*[a-z](?:\s*[,–—-]\s*[a-z])*\)",caption,re.I):
        out["reason"]="grouped_panel_markers";return out
    if not matches:
        out["reason"]="no_explicit_panel_markers";return out
    labels=[m.group(1).lower() for m in matches]
    if len(set(labels))!=len(labels):
        out["reason"]="duplicate_panel_markers";return out
    pre=caption[:matches[0].start()]
    # Permit a figure identifier followed directly by a marker, or an explicit
    # colon ending a common description. A suffix marker is otherwise ambiguous.
    is_prefix=not pre.strip() or pre.rstrip().endswith(":") or re.fullmatch(
        r"\s*(?:Fig(?:ure)?\.?)\s*[Ss]?\d+\s*[.:]?\s*",pre,re.I)
    if not is_prefix:
        # Suffix style: "quantity (a), other quantity (b) and third (c)."
        # Require a marker at the end and explicit intervening separators.
        if not re.fullmatch(r"[\s.]*",caption[matches[-1].end():]):
            out["reason"]="mixed_or_ambiguous_marker_grammar";return out
        header=re.match(r"\s*(?:Fig(?:ure)?\.?)\s*[Ss]?\d+\s*[.:]?\s*",caption,re.I)
        clauses={}
        for i,m in enumerate(matches):
            start=(header.end() if header else 0) if i==0 else matches[i-1].end()
            if i:
                separator=re.match(r"\s*(?:[,;]\s*(?:and\b\s*)?|and\b\s+)",caption[start:m.start()],re.I)
                if not separator:
                    out["reason"]="ambiguous_suffix_delimiter";return out
                start+=separator.end()
            raw=caption[start:m.start()]
            if not raw.strip() or re.fullmatch(r"(?:and|or|&)\s*",raw.strip(),re.I):
                out["reason"]="empty_suffix_clause";return out
            clauses[labels[i]]={"text":raw.strip(),"marker_span":[m.start(),m.end()],
                                "clause_span":[start,m.start()]}
        out.update(clauses=clauses,common_prefix=caption[:header.end()] if header else "",
                   status="explicit_clause_candidates",grammar="suffix_literal")
        return out
    clauses={}
    for i,m in enumerate(matches):
        end=matches[i+1].start() if i+1<len(matches) else len(caption)
        raw=caption[m.end():end]
        # A delimiter before a following marker is required. In particular,
        # '(a) and (b)' and '(a),(b)' must not generate separate clauses.
        if i+1<len(matches) and not re.search(r"[,;.:]\s*$",raw):
            out["reason"]="ambiguous_clause_delimiter";return out
        text=raw.strip(" \t\r\n,;:")
        if not text or re.fullmatch(r"(?:and|or|&|[-–—])\.?",text,re.I):
            out["reason"]="empty_or_grouped_clause";return out
        clauses[labels[i]]={"text":text,"marker_span":[m.start(),m.end()],
                           "clause_span":[m.end(),end]}
    out.update(clauses=clauses,common_prefix=pre,status="explicit_clause_candidates")
    return out


def ocr_labels(image, expected, min_confidence=65):
    """Local Tesseract candidates only. Standalone capital/parenthesized labels."""
    import pytesseract
    data=pytesseract.image_to_data(image,config="--psm 11",
                                   output_type=pytesseract.Output.DICT)
    result=[]
    for i,raw in enumerate(data["text"]):
        m=BARE_LABEL.fullmatch(raw)
        if not m or float(data["conf"][i])<min_confidence:
            continue
        label=(m[1] or m[2]).lower()
        if label not in expected:
            continue
        x,y,w,h=(int(data[k][i]) for k in ("left","top","width","height"))
        result.append(dict(label=label,bbox_px=[x,y,x+w,y+h],
                           source="local_ocr_candidate",text=raw,
                           confidence=float(data["conf"][i])))
    return result


def _rect(rect, width, height):
    if len(rect)!=4 or any(isinstance(v,bool) or not isinstance(v,int) for v in rect):
        raise ValueError("bbox must contain four integer pixel coordinates")
    a,b,c,d=rect
    if not (0<=a<c<=width and 0<=b<d<=height):
        raise ValueError("bbox outside image or empty")
    return a,b,c,d


def _strip_frame(mask):
    """Suppress only four near-edge continuous sides of a rectangular frame.

    Preserve coordinates and report removed strips; never modify source pixels.
    Refuse to classify a single long plot axis as a shared frame.
    """
    outer=bounds(mask)
    if not outer:
        return mask.copy(),[]
    x0,y0,x1,y1=outer
    h,w=y1-y0,x1-x0
    z=mask[y0:y1,x0:x1]
    if min(h,w)<40:
        return mask.copy(),[]
    n=max(2,min(8,round(min(h,w)*.025)))
    rows=np.flatnonzero(z.mean(axis=1)>=.97)
    cols=np.flatnonzero(z.mean(axis=0)>=.97)
    top=[int(v) for v in rows if v<n]
    bottom=[int(v) for v in rows if v>=h-n]
    left=[int(v) for v in cols if v<n]
    right=[int(v) for v in cols if v>=w-n]
    if not all((top,bottom,left,right)):
        return mask.copy(),[]
    strips=[[x0,y0,x1,y0+max(top)+1],
            [x0,y0+min(bottom),x1,y1],
            [x0,y0,x0+max(left)+1,y1],
            [x0+min(right),y0,x1,y1]]
    out=mask.copy()
    for a,b,c,d in strips:out[b:d,a:c]=False
    return out,strips


def _center(label,axis):
    b=label["bbox_px"]
    return (b[axis]+b[axis+2])/2


def _partition(mask, labels, region, min_panel_ink=12, budget=None):
    """Recursive labelled XY partition. Only cuts with no visible ink.

    Thin gutters as narrow as one pixel are supported. Multiple possible
    topologies are retained; no rank-based scientific identity is asserted.
    """
    if budget is None:budget={"remaining":2000,"truncated":False}
    budget["remaining"]-=1
    if budget["remaining"]<0:
        budget["truncated"]=True
        return []
    x0,y0,x1,y1=region
    if len(labels)==1:
        b=bounds(mask[y0:y1,x0:x1])
        if not b or mask[y0:y1,x0:x1].sum()<min_panel_ink:return []
        q=[b[0]+x0,b[1]+y0,b[2]+x0,b[3]+y0]
        a=labels[0]["bbox_px"]
        if not (x0<=a[0]<a[2]<=x1 and y0<=a[1]<a[3]<=y1):return []
        q=[min(q[0],a[0]),min(q[1],a[1]),max(q[2],a[2]),max(q[3],a[3])]
        return [[dict(label=labels[0]["label"],bbox_px=q,label_evidence=labels[0])]]
    layouts=[]
    for axis in (0,1):
        ordered=sorted(labels,key=lambda v:_center(v,axis))
        occupancy=mask[y0:y1,x0:x1].any(axis=0 if axis==0 else 1)
        lo=region[axis];hi=region[axis+2]
        for i in range(1,len(ordered)):
            a=max(v["bbox_px"][axis+2] for v in ordered[:i])
            b=min(v["bbox_px"][axis] for v in ordered[i:])
            if a>=b:continue
            # A gap may be very narrow but must not cross any non-shared ink.
            valid=[k for k in range(max(a,lo+2),min(b,hi-2)+1)
                   if 0<=k-lo<len(occupancy) and not occupancy[k-lo]]
            if not valid:continue
            groups=[]
            for k in valid:
                if groups and k==groups[-1][-1]+1:groups[-1].append(k)
                else:groups.append([k])
            if len(groups)>4:budget["truncated"]=True
            for gap in sorted(groups,key=len,reverse=True)[:4]:
                cut=gap[len(gap)//2]
                r1=list(region);r2=list(region);r1[axis+2]=cut;r2[axis]=cut
                for p in _partition(mask,ordered[:i],r1,min_panel_ink,budget):
                    for q in _partition(mask,ordered[i:],r2,min_panel_ink,budget):
                        layouts.append(p+q)
                        if len(layouts)>=32:
                            budget["truncated"]=True
                            return layouts
    return layouts


def _shared_top_band(mask, labels):
    """Propose (not classify) a detached top band spanning label groups."""
    if len(labels)<2:return None
    top=min(o["bbox_px"][1] for o in labels)
    xs=[_center(o,0) for o in labels]
    if top<5 or max(xs)-min(xs)<mask.shape[1]*.2:return None
    # A common title/legend can be isolated above the first label row.
    # Preserve it as unknown shared content; never discard it from evidence.
    region=mask[:max(0,top-2)]
    b=bounds(region)
    if not b:return None
    if top-b[3]<2 or b[2]-b[0]<mask.shape[1]*.15:return None
    if not (b[0]<max(xs) and b[2]>min(xs)):return None
    return {"bbox_px":b,"source":"detached_top_band_heuristic",
            "role":"shared_content_candidate_unknown"}


def analyze(image,caption,labels=None,shared_regions=(),use_ocr=False,expected_labels=None):
    """Generate label-anchored candidate regions and explicit caption matches.

    shared_regions are caller-identified, never inferred as panel semantics.
    All shared geometry is preserved separately; no silent assignment.
    """
    im=image.convert("RGB");w,h=im.size
    parsed=caption_clauses(caption)
    from_caption=set(parsed["clauses"]) or {m.group(1).lower() for m in LABEL.finditer(caption)}
    expected=set(expected_labels) if expected_labels is not None else from_caption
    if any(not re.fullmatch(r"[a-z]",v) for v in expected):
        raise ValueError("invalid expected label")
    if from_caption and expected!=from_caption:
        raise ValueError("expected labels contradict caption")
    result=dict(schema_version="0.3",status="review_required",downstream_eligible=False,
                expected_labels=sorted(expected),expected_source="caller_hint" if expected_labels is not None else "caption",
                image_size_px=[w,h],caption_evidence=parsed,labels=[],shared_regions=[],
                frame_strips=[],layouts=[],review_reasons=[])
    if labels is None:
        labels=ocr_labels(im,expected) if use_ocr and expected else []
    if len(labels)>8 or len(expected)>8:
        result["review_reasons"].append("too_many_labels");return result
    for obj in labels:
        _rect(obj["bbox_px"],w,h)
        if not re.fullmatch(r"[a-z]",obj["label"]):raise ValueError("invalid panel label")
    result["labels"]=labels
    mask=np.asarray(im).min(axis=2)<245
    mask,strips=_strip_frame(mask);result["frame_strips"]=strips
    if strips:result["review_reasons"].append("shared_frame_candidate_removed_for_segmentation")
    for reg in shared_regions:
        a,b,c,d=_rect(reg["bbox_px"],w,h)
        if not reg.get("source"):raise ValueError("shared-region provenance required")
        if any(max(a,o["bbox_px"][0])<min(c,o["bbox_px"][2]) and
               max(b,o["bbox_px"][1])<min(d,o["bbox_px"][3]) for o in labels):
            raise ValueError("shared region overlaps label")
        mask[b:d,a:c]=False;result["shared_regions"].append(reg)
    if shared_regions:result["review_reasons"].append("caller_marked_shared_region_not_assigned")
    names=[o["label"] for o in labels]
    if len(names)<2 or len(set(names))!=len(names) or set(names)!=expected:
        result["review_reasons"].append("missing_duplicate_or_unexpected_labels")
        return result
    budget={"remaining":2000,"truncated":False}
    raw=_partition(mask,labels,[0,0,w,h],budget=budget)
    result["search_truncated"]=budget["truncated"]
    if budget["truncated"]:
        result["review_reasons"].append("geometry_search_truncated")
    unique={}
    total_ink=int(mask.sum())
    for p in raw:
        # Reject sliver panels: a cut separating only a label or axis text
        # from its graph is a typical false split. Small genuine insets are
        # deliberately left to review rather than falsely assigned.
        if any((v["bbox_px"][2]-v["bbox_px"][0])<.12*w or
               (v["bbox_px"][3]-v["bbox_px"][1])<.12*h or
               mask[v["bbox_px"][1]:v["bbox_px"][3],
                    v["bbox_px"][0]:v["bbox_px"][2]].sum()<.04*total_ink
               for v in p):
            continue
        p.sort(key=lambda v:v["label"])
        key=tuple((v["label"],tuple(v["bbox_px"])) for v in p)
        unique[key]=p
    for p in unique.values():
        for v in p:
            v["caption_clause"]=parsed["clauses"].get(v["label"])
            v["association_status"]="candidate" if v["caption_clause"] else "unresolved"
        result["layouts"].append(p)
    if len(unique)!=1 and not shared_regions:
        shared=_shared_top_band(mask,labels)
        if shared:
            alternative=analyze(im,caption,labels,[shared],False,expected_labels)
            result["shared_region_hypotheses"]=[dict(region=shared,
                layouts=alternative["layouts"],status="review_required")]
            result["review_reasons"].append("possible_shared_top_content")
    if len(unique)!=1:
        result["review_reasons"].append("no_unique_label_anchored_layout")
    if parsed["status"]!="explicit_clause_candidates":
        result["review_reasons"].append("caption_association_ambiguous")
    if len(unique)==1 and parsed["status"]=="explicit_clause_candidates" and not budget["truncated"]:
        result["status"]="candidate_requires_independent_review"
    result["review_reasons"].append("scientific_association_not_independently_verified")
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("image",type=Path);p.add_argument("--caption-file",type=Path,required=True)
    p.add_argument("--evidence",type=Path,help="JSON with labels and shared_regions")
    p.add_argument("--ocr",action="store_true");p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    evidence=json.loads(a.evidence.read_text()) if a.evidence else {}
    with Image.open(a.image) as im:
        result=analyze(im,a.caption_file.read_text(),evidence.get("labels"),
                       evidence.get("shared_regions",()),a.ocr,evidence.get("expected_labels"))
    from pdf_evidence import sha256_file
    result["source_image_sha256"]=sha256_file(a.image)
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2,ensure_ascii=False)


if __name__=="__main__":main()
