"""Opt-in scale-aware label evidence in the original image coordinate frame.

No corpus, annotation, reference image or external model dependency.
Alternative scales are correlated observations, not independent votes.
Fallback discoveries are deliberately review-only in panel_engine.
"""
from __future__ import annotations
import math
import numpy as np
from PIL import Image
from panel_geometry import region_proposals,box_iou
from panel_labels import detect_labels
from panel_glyphs import match_glyph_group
from panel_local_evidence import windows,local_ocr,component_ocr

WIDTHS=(640,960)
CORE_WIDTHS=(200,260,340)
MAX_PIXELS=10_000_000

def map_box(box,view_size,source_size):
    """Float half-open source box; no rounding until actual raster slicing."""
    if len(box)!=4 or any(not math.isfinite(v) for v in box):raise ValueError("invalid box")
    w,h=view_size;W,H=source_size
    if min(w,h,W,H)<=0:raise ValueError("invalid image size")
    x,y,z,t=box
    b=[max(0,min(W,x*W/w)),max(0,min(H,y*H/h)),
       max(0,min(W,z*W/w)),max(0,min(H,t*H/h))]
    if b[2]<=b[0] or b[3]<=b[1]:raise ValueError("empty projected box")
    return b

def mapped(hit,view_size,source_size,stage):
    """Retain source and working boxes; nested OCR observations stay scoped."""
    out=dict(hit)
    for key in ("bbox_px","word_bbox_px","search_bbox_px","support_bbox_px"):
        if key in hit:
            out["working_"+key]=hit[key]
            out[key]=map_box(hit[key],view_size,source_size)
    if "observations" in hit:
        out["observations"]=[mapped(v,view_size,source_size,stage) for v in hit["observations"]]
    out.update(stage=stage,working_size=list(view_size),source_size=list(source_size),
               coordinate_frame="source_pixels_top_left")
    return out

def supported(v):
    return ((v.get("kind") in ("explicit","attached") and (v.get("confidence") or 0)>=65)
            or v.get("source")=="coherent_local_glyph_templates")

def cluster(candidates):
    # Complete linkage avoids a long chain bridging distinct physical labels.
    groups=[]
    for v in sorted(candidates,key=lambda x:(*x["bbox_px"],x["stage"])):
        matches=[g for g in groups if all(box_iou(v["bbox_px"],x["bbox_px"])>=.30 for x in g)]
        if len(matches)==1:matches[0].append(v)
        else:groups.append([v])
    return groups

def fuse(expected,candidates):
    """Find review priorities, preserving every competing physical cluster."""
    result={}
    for label in sorted(expected):
        groups=[]
        for g in cluster([v for v in candidates if v["label"]==label]):
            strong=[v for v in g if supported(v)]
            # Do not reward repeated OCR transforms as independent votes.
            # Deduplicate identical rectangles for medoid computation.
            eligible=strong or g
            unique={tuple(v["bbox_px"]):v for v in eligible}
            choices=list(unique.values())
            medoid=max(choices,key=lambda v:sum(box_iou(v["bbox_px"],x["bbox_px"]) for x in choices))
            groups.append(dict(observations=g,representative=medoid,supported=bool(strong)))
        strong=[i for i,g in enumerate(groups) if g["supported"]]
        p=strong[0] if len(strong)==1 else None
        if p is not None and any(j!=p and any(v["kind"] in ("explicit","attached") for v in g["observations"])
                                  for j,g in enumerate(groups)):p=None
        result[label]=dict(groups=groups,priority=p,status="review_priority" if p is not None else "unresolved")
    conflicts=[]
    keys=sorted(result)
    for i,a in enumerate(keys):
        for b in keys[i+1:]:
            x,y=result[a],result[b]
            if x["priority"] is None or y["priority"] is None:continue
            bx=x["groups"][x["priority"]]["representative"]["bbox_px"]
            by=y["groups"][y["priority"]]["representative"]["bbox_px"]
            if box_iou(bx,by)>.30:conflicts.append([a,b])
    for a,b in conflicts:
        for l in (a,b):result[l].update(priority=None,status="cross_identity_conflict")
    return dict(labels=result,cross_identity_conflicts=conflicts,downstream_eligible=False)

def _view(image,width):
    w,h=image.size
    size=(width,max(1,round(h*width/w)))
    if size[0]*size[1]>MAX_PIXELS:return None
    return image.resize(size,Image.Resampling.LANCZOS)

def core_trials(image,expected,geometry):
    cores=geometry["dense_cores"]
    if not 3<=len(cores)==len(expected)<=8:return []
    widths=[b[2]-b[0] for b in cores]
    if min(widths)<=0 or max(widths)/min(widths)>1.35:return []
    out=[]
    for target in CORE_WIDTHS:
        width=max(1,round(image.width*target/float(np.median(widths))))
        view=_view(image,width)
        if view is None:continue
        sx,sy=view.width/image.width,view.height/image.height
        scaled=[[round(b[0]*sx),round(b[1]*sy),round(b[2]*sx),round(b[3]*sy)] for b in cores]
        r=match_glyph_group(view,expected,dict(dense_cores=scaled))
        out.append(dict(stage=f"core_{target}",working_size=list(view.size),
                        candidates=[mapped(v,view.size,image.size,f"core_{target}") for v in r["candidates"]],
                        evidence=r))
    return out

def detect_scale_aware(image,expected,geometry,baseline=None,local_budget=12):
    """Bounded fallback candidate discovery; baseline is retained separately.

    Native and normalized OCR are scored in source coordinates. Priors are
    caption identities only. Novel fallback evidence is not promoted into
    the existing strict acceptance gate.
    """
    im=image.convert("RGB")
    base=baseline if baseline is not None else detect_labels(im,expected,geometry,local_budget=local_budget)
    pool=[mapped(v,im.size,im.size,"native") for v in base["candidates"]]
    runs=[];local=[];components=[]
    if expected:
        for width in WIDTHS:
            if width==im.width:continue
            view=_view(im,width)
            if view is None:continue
            stage=f"width_{width}"
            r=detect_labels(view,expected,region_proposals(view),local_budget=local_budget)
            hits=[mapped(v,view.size,im.size,stage) for v in r["candidates"]]
            pool+=hits
            runs.append(dict(stage=stage,working_size=list(view.size),candidates=hits,evidence=r))
        if expected-{v["label"] for v in pool if supported(v)}:
            for r in core_trials(im,expected,geometry):
                runs.append(r);pool+=r["candidates"]
        if expected-{v["label"] for v in pool if supported(v)}:
            for roi in windows(im,geometry):
                local.extend(mapped(v,im.size,im.size,"region_ocr") for v in local_ocr(im,roi,expected))
            pool+=local
        if expected-{v["label"] for v in pool if supported(v)}:
            components=[mapped(v,im.size,im.size,"component_ocr") for v in component_ocr(im,expected,geometry)]
            pool+=components
    fusion=fuse(expected,pool)
    priorities=[]
    for l,r in fusion["labels"].items():
        if r["priority"] is None:continue
        group=r["groups"][r["priority"]]
        v=dict(group["representative"])
        # Round only at the interface to the legacy geometry engine.
        # Preserve exact projected marker box for module scoring.
        b=v["bbox_px"]
        v["projected_bbox_px"]=b
        v["bbox_px"]=[max(0,math.floor(b[0])),max(0,math.floor(b[1])),
                      min(im.width,math.ceil(b[2])),min(im.height,math.ceil(b[3]))]
        priorities.append(v)
    return dict(status="scale_review_pool",baseline=base,candidates=priorities,
                candidate_pool=pool,scale_runs=runs,local_candidates=local,
                component_candidates=components,fusion=fusion,
                review_only=True,coordinate_frame="source_pixels_top_left")
