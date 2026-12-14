"""Local glyph-template evidence for low-resolution, isolated capital labels.

Templates are generated from installed fonts; no downloaded model or font
bundles. Search includes distractor letters/digits, not just expected IDs.
A coherent set of distinct glyphs is required, never sequence completion.
"""
from __future__ import annotations
from functools import lru_cache
from pathlib import Path
import hashlib
import math
import string
import numpy as np
import cv2
from PIL import Image,ImageDraw,ImageFont
from panel_geometry import box_iou

FONT_NAMES=("LiberationSerif-Bold.ttf","LiberationSans-Bold.ttf","DejaVuSerif-Bold.ttf","DejaVuSans-Bold.ttf")

@lru_cache(maxsize=1)
def _templates():
    families={}
    for name in FONT_NAMES:
        try:
            probe=ImageFont.truetype(name,12)
            path=Path(probe.path)
            if not path.is_file():continue
            digest=hashlib.sha256(path.read_bytes()).hexdigest()
        except (OSError,AttributeError,TypeError):continue
        items=[]
        for size in range(8,19):
            font=ImageFont.truetype(str(path),size)
            for letter in string.ascii_uppercase+string.digits:
                canvas=Image.new("L",(size*3,size*3));d=ImageDraw.Draw(canvas)
                d.text((size//2,size//2),letter,font=font,fill=255)
                b=canvas.getbbox()
                if b:
                    glyph=np.asarray(canvas.crop(b))
                    items.append((letter,size,np.pad(glyph,2),glyph.shape))
        families[name]=(digest,items)
    return families

def _match_glyph_group_at_scale(image,expected,geometry):
    """Search similar, separated dense regions for one actual glyph each."""
    cores=geometry["dense_cores"]
    result=dict(status="review_required",candidates=[],families=[],reason=None)
    if len(cores)!=len(expected) or not 3<=len(cores)<=8:
        result["reason"]="no_complete_disjoint_dense_region_set";return result
    if any(box_iou(a,b)>.02 for i,a in enumerate(cores) for b in cores[i+1:]):
        result["reason"]="overlapping_dense_regions";return result
    sizes=np.array([[b[2]-b[0],b[3]-b[1]] for b in cores])
    if np.any(sizes.max(axis=0)/sizes.min(axis=0)>1.35):
        result["reason"]="heterogeneous_dense_regions";return result
    gray=np.asarray(image.convert("L"))
    for family,(digest,templates) in _templates().items():
        matches=[]
        for core in cores:
            x,y,z,t=core
            roi=gray[y:min(t,y+max(22,round(.16*(t-y)))),x:min(z,x+max(24,round(.13*(z-x))))]
            scores={}
            # Bright glyphs on dense/dark images and dark glyphs on light
            # images. Family-wide polarity is assessed below.
            for polarity in ("bright","dark"):
                source=roi if polarity=="bright" else 255-roi
                best={}
                for label,size,template,shape in templates:
                    if template.shape[0]>source.shape[0] or template.shape[1]>source.shape[1]:continue
                    _,score,_,p=cv2.minMaxLoc(cv2.matchTemplate(source,template,cv2.TM_CCOEFF_NORMED))
                    if not np.isfinite(score):continue
                    if label not in best or score>best[label]["score"]:
                        a,b=p;h,w=shape
                        best[label]=dict(label=label,score=float(score),font_size=size,
                            bbox_px=[x+a+2,y+b+2,x+a+2+w,y+b+2+h],polarity=polarity,
                            support_bbox_px=[x+a,y+b,x+a+template.shape[1],y+b+template.shape[0]])
                scores[polarity]=sorted(best.values(),key=lambda v:v["score"],reverse=True)[:3]
            matches.append(scores)
        for polarity in ("bright","dark"):
            if any(len(v[polarity])<2 for v in matches):continue
            top=[v[polarity][0] for v in matches]
            margins=[v[polarity][0]["score"]-v[polarity][1]["score"] for v in matches]
            offsets=np.asarray([[v["bbox_px"][0]-c[0],v["bbox_px"][1]-c[1]] for v,c in zip(top,cores)])
            coherent=bool(np.max(np.ptp(offsets,axis=0))<=5 and
                          max(v["font_size"] for v in top)-min(v["font_size"] for v in top)<=4)
            result["families"].append(dict(family=family,font_sha256=digest,polarity=polarity,
                top=top,alternatives=[v[polarity] for v in matches],
                min_score=min(v["score"] for v in top),min_margin=min(margins),
                mean_score=float(np.mean([v["score"] for v in top])),coherent=coherent))
    if not result["families"]:
        result["reason"]="no_local_fonts_available";return result
    # Font/polarity selected on visual support, before comparing expected IDs.
    ranked=sorted(result["families"],key=lambda v:v["mean_score"],reverse=True)
    best=ranked[0]
    top=best["top"]
    if (not best["coherent"] or best["min_score"]<.85 or best["min_margin"]<.015 or
        {v["label"].lower() for v in top}!=set(expected) or len({v["label"] for v in top})!=len(top)):
        result["reason"]="glyph_group_insufficient_visual_support";return result
    for alternative in ranked[1:]:
        if (alternative["coherent"] and alternative["mean_score"]>=best["mean_score"]-.025
            and [v["label"] for v in alternative["top"]]!=[v["label"] for v in top]):
            result["reason"]="competing_font_identity_group";return result
    result["candidates"]=[dict(label=v["label"].lower(),text=v["label"],kind="bare",
        bbox_px=v["bbox_px"],source="coherent_local_glyph_templates",
        template_score=v["score"],font_size=v["font_size"],font=best["family"],
        font_sha256=best["font_sha256"],polarity=v["polarity"],
        support_bbox_px=v["support_bbox_px"],confidence=None) for v in top]
    result["status"]="glyph_group_candidate";result["reason"]=None
    return result


# Bounded search at predeclared scales, independent of any evaluation labels.
# Keep original behavior on the original pixel grid when it already works.
_FALLBACK_SCALES = (0.75, 0.5, 0.375, 0.25)
_NORMALIZED_WIDTHS = (850, 650)

def _box_to_source(box, sx, sy, width, height):
    """Map half-open bounds outwards from resized to original pixels."""
    return [max(0, math.floor(box[0]/sx)), max(0, math.floor(box[1]/sy)),
            min(width, math.ceil(box[2]/sx)), min(height, math.ceil(box[3]/sy))]

def match_glyph_group(image, expected, geometry):
    """Try reduced scales for large raster inputs without granting acceptance."""
    original = _match_glyph_group_at_scale(image, expected, geometry)
    if (original["status"] == "glyph_group_candidate"
            or original["reason"] != "glyph_group_insufficient_visual_support"
            or max(image.size) < 1400):
        return original
    width, height = image.size
    accepted = []
    attempts = []
    factors = list(dict.fromkeys((*_FALLBACK_SCALES,
                                  *(w/width for w in _NORMALIZED_WIDTHS if w<width))))
    for factor in factors:
        rw, rh = round(width*factor), round(height*factor)
        if min(rw, rh) < 128:
            continue
        sx, sy = rw/width, rh/height
        cores = [[math.floor(b[0]*sx), math.floor(b[1]*sy),
                  math.ceil(b[2]*sx), math.ceil(b[3]*sy)]
                 for b in geometry["dense_cores"]]
        result = _match_glyph_group_at_scale(
            image.resize((rw, rh), Image.Resampling.LANCZOS), expected,
            {**geometry, "dense_cores": cores})
        attempts.append(dict(scale=factor, status=result["status"],
                             reason=result["reason"]))
        if result["status"] != "glyph_group_candidate":
            continue
        for candidate in result["candidates"]:
            candidate["source"] = "coherent_local_glyph_templates"
            candidate["search_scale"] = [sx, sy]
            for key in ("bbox_px", "support_bbox_px"):
                candidate[key] = _box_to_source(candidate[key], sx, sy, width, height)
        accepted.append((factor, result["candidates"]))
    original["scale_attempts"] = attempts
    if not accepted:
        return original
    factor, candidates = accepted[0]
    # Ordered here by the same physical core, not by the expected label sequence.
    for _, other in accepted[1:]:
        if any(a["label"] != b["label"]
               or box_iou(a["bbox_px"], b["bbox_px"]) < .40
               for a, b in zip(candidates, other)):
            original["reason"] = "conflicting_glyph_evidence_across_scales"
            return original
    original.update(status="glyph_group_candidate", reason=None,
                    candidates=candidates, chosen_search_scale=factor)
    return original
