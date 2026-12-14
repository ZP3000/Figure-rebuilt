"""Local label candidate engine. No guessed identities or model API."""
from __future__ import annotations
import math,re
import numpy as np
from PIL import Image,ImageOps
from panel_geometry import box_iou

EXPLICIT=re.compile(r"^\s*(?:\(([A-Za-z])\)|([a-zA-Z])[.)])")
BARE=re.compile(r"^[A-Za-z]$")
AGE=re.compile(r"^\s*\d+\s*(?:d|h|days?|hours?)\.?$",re.I)

def token_label(token):
    t=token.strip();m=EXPLICIT.match(t)
    if m:
        suffix=t[m.end():].strip()
        if not m[1] and suffix and not AGE.fullmatch(suffix):return None
        return (m[1] or m[2]).lower(), "explicit" if not suffix else "attached",m.end(),suffix
    if BARE.fullmatch(t):return t.lower(),"bare",len(t),""
    return None

def _observations(image,expected,scale,psm,source,offset,size,timeout=3):
    import pytesseract
    view=image.resize((image.width*scale,image.height*scale),Image.Resampling.LANCZOS) if scale!=1 else image
    try:
        data=pytesseract.image_to_data(view,config=f"--psm {psm}",output_type=pytesseract.Output.DICT,timeout=timeout)
    except RuntimeError:return [],"ocr_timeout"
    result=[];ox,oy=offset;W,H=size
    for i,t in enumerate(data["text"]):
        parsed=token_label(t)
        if not parsed:continue
        label,kind,length,suffix=parsed
        if label not in expected:continue
        conf=float(data["conf"][i])
        if conf<35:continue
        x,y,w,h=(int(data[k][i]) for k in ("left","top","width","height"))
        b=[max(0,ox+math.floor(x/scale)),max(0,oy+math.floor(y/scale)),
           min(W,ox+math.ceil((x+w)/scale)),min(H,oy+math.ceil((y+h)/scale))]
        if b[2]<=b[0] or b[3]<=b[1]:continue
        word_box=b[:]
        if kind=="attached":
            b[2]=min(b[2],b[0]+max(1,round((b[2]-b[0])*length/len(t.strip()))))
        result.append(dict(label=label,text=t,kind=kind,confidence=conf,bbox_px=b,
                           word_bbox_px=word_box,suffix=suffix,scale=scale,source=source))
    return result,None

def _corner_match(b,cores):
    cx=(b[0]+b[2])/2;cy=(b[1]+b[3])/2
    candidates=[]
    for i,c in enumerate(cores):
        w,h=c[2]-c[0],c[3]-c[1]
        if w<=0 or h<=0:continue
        for ax in (c[0],c[2]):
            for ay in (c[1],c[3]):
                dx=abs(cx-ax)/w;dy=abs(cy-ay)/h
                if dx<=.20 and dy<=.18:candidates.append((dx+dy,i))
    return min(candidates)[1] if candidates else None

def _cluster(hits):
    groups=[];order={"explicit":3,"attached":2,"bare":1}
    for o in sorted(hits,key=lambda v:(order[v["kind"]],v["confidence"]),reverse=True):
        group=next((g for g in groups if g[0]["label"]==o["label"] and box_iou(g[0]["bbox_px"],o["bbox_px"])>=.28),None)
        if group is None:groups.append([o])
        else:group.append(o)
    return groups

def _probe_regions(image,geometry):
    W,H=image.size;rois=[]
    for c in geometry["dense_cores"]+geometry["gutter_regions"]+geometry["structural_cores"]:
        x,y,z,t=c;w=z-x;h=t-y
        if w<.07*W or h<.07*H or w>.96*W and h>.96*H:continue
        dx=max(20,round(.18*w));dy=max(15,round(.15*h))
        for cy in (y,t):
            q=[max(0,x-round(.04*w)),max(0,cy-round(.05*h) if cy==y else cy-dy),
               min(W,x+dx),min(H,cy+dy if cy==y else cy+round(.06*h))]
            if q[2]-q[0]<8 or q[3]-q[1]<8:continue
            if not any(box_iou(q,b)>.60 for b in rois):rois.append(q)
    return rois[:24]

def detect_labels(image,expected,geometry,local_budget=24):
    im=image.convert("RGB");W,H=im.size;hits=[];failures=[];runs=[]
    if not expected:return dict(candidates=[],all_observations=[],failures=[],runs=[],status="no_caption_label_set")
    for scale in (1,2,3):
        if W*H*scale*scale>20_000_000:continue
        obs,err=_observations(im,expected,scale,11,"global_ocr",(0,0),(W,H))
        hits+=obs;runs.append(dict(source="global_ocr",scale=scale,count=len(obs),error=err))
        if err:failures.append(err)
        if scale>=2:
            explicit=[g[0] for g in _cluster(hits) if g[0]["kind"]=="explicit" and g[0]["confidence"]>=70]
            if len(explicit)==len(expected) and set(v["label"] for v in explicit)==set(expected):break
    strong={g[0]["label"] for g in _cluster(hits) if g[0]["kind"]=="explicit" and g[0]["confidence"]>=70}
    probes=[]
    if strong!=set(expected):
        for q in _probe_regions(im,geometry)[:local_budget]:
            a,b,c,d=q;gray=ImageOps.autocontrast(ImageOps.grayscale(im.crop(q)));arr=np.asarray(gray)
            views=[("local_contrast",gray)]
            if np.median(arr)<165:
                views.append(("local_bright_glyph",Image.fromarray(np.where(arr>=max(205,np.percentile(arr,90)),0,255).astype("uint8"))))
            for kind,v in views:
                scale=max(2,min(6,round(100/max(8,v.height))))
                obs,err=_observations(v,expected,scale,11,kind,(a,b),(W,H),timeout=2)
                hits+=obs;probes.append(dict(bbox_px=q,transform=kind,count=len(obs),error=err))
                if err:failures.append(err)
        for c in geometry["dense_cores"][:8]:
            x,y,z,t=c;w,h=z-x,t-y
            if y<5:continue
            q=[max(0,x-3),max(0,y-round(.12*h)),min(W,x+round(.14*w)),y]
            if q[2]-q[0]<8 or q[3]-q[1]<6:continue
            gray=ImageOps.autocontrast(ImageOps.grayscale(im.crop(q)));a,b=q[:2]
            obs,err=_observations(gray,expected,5,7,"local_detached_strip",(a,b),(W,H),timeout=2)
            hits+=obs;probes.append(dict(bbox_px=q,transform="local_detached_strip",count=len(obs),error=err))
            if err:failures.append(err)
    # Tight, padded corner reads recover punctuation labels near image
    # boundaries that full-page sparse OCR misses. These windows come from
    # image-only gutter proposals, never from annotated positions.
    found={g[0]["label"] for g in _cluster(hits) if g[0]["kind"]!="bare" and g[0]["confidence"]>=65}
    if found!=set(expected):
        windows=[]
        for x,y,z,t in sorted(geometry["gutter_regions"],key=lambda b:(b[2]-b[0])*(b[3]-b[1])):
            w,h=z-x,t-y
            if w<.12*W or h<.08*H:continue
            q=[max(0,x-4),max(0,y-4),min(W,x+max(18,round(.075*w))),min(H,y+max(15,round(.075*h)))]
            if q[2]-q[0]<8 or q[3]-q[1]<8:continue
            if any(box_iou(q,b)>.55 for b in windows):continue
            windows.append(q)
        for q in windows[:12]:
            v=ImageOps.expand(ImageOps.autocontrast(ImageOps.grayscale(im.crop(q))),6,fill=255)
            obs,err=_observations(v,expected,5,7,"padded_gutter_corner",(q[0]-6,q[1]-6),(W,H),timeout=2)
            hits+=obs;probes.append(dict(bbox_px=q,transform="padded_gutter_corner",count=len(obs),error=err))
            if err:failures.append(err)
    candidates=[];excluded=[]
    cores=geometry["dense_cores"]+geometry["structural_cores"]+geometry["gutter_regions"]
    for group in _cluster(hits):
        o=group[0].copy();o["observations"]=group
        o["corner_core_index"]=_corner_match(o["bbox_px"],cores)
        o["corroborated"]=len({(v["source"],v["scale"]) for v in group})>1
        if o["kind"]=="explicit":
            ok=o["confidence"]>=65 or (o["confidence"]>=40 and o["corroborated"])
        elif o["kind"]=="attached":
            ok=o["confidence"]>=55 and (o["corner_core_index"] is not None or o["corroborated"])
        else:
            ok=(o["confidence"]>=60 and o["corner_core_index"] is not None and
                (o["corroborated"] or any(v["source"]!="global_ocr" for v in group)))
        if ok:candidates.append(o)
        else:excluded.append(dict(o,reason="insufficient_glyph_or_spatial_support"))
    explicit={v["label"] for v in candidates if v["kind"]!="bare"}
    if explicit==set(expected):
        keep=[]
        for v in candidates:
            if v["kind"]=="bare":excluded.append(dict(v,reason="complete_explicit_marker_set"))
            else:keep.append(v)
        candidates=keep
    glyphs=None
    if {v["label"] for v in candidates}!=set(expected):
        from panel_glyphs import match_glyph_group
        glyphs=match_glyph_group(im,expected,geometry)
        if glyphs["status"]=="glyph_group_candidate":
            for glyph in glyphs["candidates"]:
                if any(v["label"]==glyph["label"] and box_iou(v["bbox_px"],glyph["bbox_px"])>=.25 for v in candidates):continue
                candidates.append(glyph)
    return dict(candidates=candidates,all_observations=hits,excluded=excluded,
                probes=probes,runs=runs,failures=failures,glyph_evidence=glyphs,status="candidate_pool")
