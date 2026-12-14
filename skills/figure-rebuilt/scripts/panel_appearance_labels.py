"""Appearance-specific local label evidence, separated from identity assignment.

The input is a source image plus image-derived regions; no reference boxes.
Hue masks isolate colored glyphs, and bright rectangular patches isolate
dark glyphs on micrographs. OCR must read actual token punctuation. Evidence
is review-only and retains original geometry, source mask, and search region.
"""
from __future__ import annotations
import math
import cv2
import numpy as np
from PIL import Image,ImageOps
from panel_geometry import box_iou
from panel_labels import token_label

def corner_windows(image,geometry,limit=32):
    W,H=image.size;out=[]
    for x,y,z,t in geometry["dense_cores"]+geometry["structural_cores"]:
        w,h=z-x,t-y
        if w<.09*W or h<.07*H or w>.95*W and h>.95*H:continue
        dx=max(20,round(.15*w));dy=max(16,round(.15*h))
        for cx,cy in ((x,y),(z,y),(x,t),(z,t)):
            b=[max(0,cx-(dx if cx==z else round(.025*w))),
               max(0,cy-(dy if cy==t else round(.025*h))),
               min(W,cx+(dx if cx==x else round(.025*w))),
               min(H,cy+(dy if cy==y else round(.025*h)))]
            if b[2]-b[0]<10 or b[3]-b[1]<10:continue
            if not any(box_iou(b,v)>.72 for v in out):out.append(b)
    return out[:limit]

def hue_masks(rgb):
    hsv=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV)
    h,s,v=cv2.split(hsv)
    valid=(s>=100)&(v>=85)
    if valid.sum()<12:return []
    hist=np.bincount(h[valid],minlength=180)
    smooth=sum(np.roll(hist,i) for i in range(-4,5))
    peaks=[]
    for peak in np.argsort(-smooth,kind="stable"):
        if smooth[peak]<12:break
        if any(min(abs(int(peak)-p),180-abs(int(peak)-p))<18 for p in peaks):continue
        peaks.append(int(peak))
        if len(peaks)==3:break
    return [(p,valid&(np.minimum(abs(h.astype(np.int16)-p),180-abs(h.astype(np.int16)-p))<=9)) for p in peaks]

def glyph_groups(mask):
    """Group neighboring same-baseline colored connected components.

    No expected-label sequence or panel order used. Very dense masks abstain.
    """
    H,W=mask.shape
    if mask.mean()>.50:return []
    _,_,stats,_=cv2.connectedComponentsWithStats(mask.astype("uint8"),8)
    cs=[]
    for x,y,w,h,area in stats[1:]:
        if area>=3 and 4<=h<=.95*H and 1<=w<=.8*W and .10<=area/(w*h)<=1.0:
            cs.append([int(x),int(y),int(x+w),int(y+h)])
    if not cs or len(cs)>48:return []
    # Join glyphs sharing a vertical band and small horizontal gap. Use
    # components with comparable height; very long annotation arrows stay out.
    groups=[]
    for b in sorted(cs,key=lambda q:(q[0],q[1])):
        matches=[]
        for g in groups:
            a=g[-1];h1=a[3]-a[1];h2=b[3]-b[1]
            ov=max(0,min(a[3],b[3])-max(a[1],b[1]))
            gap=b[0]-a[2]
            if ov>=.35*min(h1,h2) and max(h1,h2)<=3*min(h1,h2) and -.3*max(h1,h2)<=gap<=.65*max(h1,h2):
                matches.append(g)
        if len(matches)==1:matches[0].append(b)
        else:groups.append([b])
    result=[]
    for g in groups:
        b=[min(q[0] for q in g),min(q[1] for q in g),max(q[2] for q in g),max(q[3] for q in g)]
        w,h=b[2]-b[0],b[3]-b[1]
        if .25<=w/h<=3.5 and h>=5 and w>=3:result.append(b)
    # An entire compact colored cluster may have disconnected punctuation;
    # include it if its bounding aspect is glyph-like.
    yy,xx=np.where(mask)
    if len(xx):
        b=[int(xx.min()),int(yy.min()),int(xx.max()+1),int(yy.max()+1)]
        if .25<=(b[2]-b[0])/(b[3]-b[1])<=3.5 and b not in result:result.append(b)
    return result[:16]

def bright_patches(gray):
    H,W=gray.shape
    mask=(gray>=222).astype("uint8")
    _,_,stats,_=cv2.connectedComponentsWithStats(mask,8)
    out=[]
    for x,y,w,h,area in stats[1:]:
        if not(8<=w<=.85*W and 8<=h<=.85*H and .6<=w/h<=4 and area/(w*h)>=.55):continue
        p=max(2,round(.15*min(w,h)))
        a,b,c,d=max(0,x-p),max(0,y-p),min(W,x+w+p),min(H,y+h+p)
        around=gray[b:d,a:c];ring=np.ones(around.shape,bool)
        ring[y-b:y+h-b,x-a:x+w-a]=False
        if not ring.any() or float(np.mean(around[ring]))>210:continue
        out.append([int(x),int(y),int(x+w),int(y+h)])
    return out[:12]

def patch_ink(gray):
    """Isolate interior dark ink in a bright patch; retain original view too."""
    H,W=gray.shape
    mask=(gray<150).astype("uint8")
    _,labels,stats,_=cv2.connectedComponentsWithStats(mask,8)
    for i,(x,y,w,h,area) in enumerate(stats[1:],1):
        if area<2 or x==0 or y==0 or x+w==W or y+h==H:
            mask[labels==i]=0
    yy,xx=np.where(mask)
    if not len(xx):return None
    x,y,z,t=map(int,(xx.min(),yy.min(),xx.max()+1,yy.max()+1))
    if t-y<5 or not .25<=(z-x)/(t-y)<=3.5:return None
    return [x,y,z,t],(255-255*mask[y:t,x:z]).astype("uint8")

def read_marker(gray,origin,expected,source,search,metadata=None):
    """OCR tight region; preserve recognized word box and original source origin."""
    import pytesseract
    H,W=gray.shape
    if H<4 or W<3 or W/H>5:return []
    scale=min(12,(160 if source=="bright_patch_ocr" else 96)/H)
    im=Image.fromarray(gray.astype("uint8")).resize((max(1,round(W*scale)),max(1,round(H*scale))),Image.Resampling.LANCZOS)
    sx,sy=im.width/W,im.height/H;pad=14
    im=ImageOps.expand(im,pad,fill=255);out=[]
    for mode in (7,10,11):
        try:d=pytesseract.image_to_data(im,config=f"--psm {mode}",output_type=pytesseract.Output.DICT,timeout=2)
        except RuntimeError:continue
        for i,token in enumerate(d["text"]):
            p=token_label(token);conf=float(d["conf"][i])
            if not p or p[0] not in expected or p[1]!="explicit" or conf<55:continue
            x,y,w,h=(int(d[k][i]) for k in ("left","top","width","height"))
            b=[origin[0]+max(0,(x-pad)/sx),origin[1]+max(0,(y-pad)/sy),
               origin[0]+min(W,(x+w-pad)/sx),origin[1]+min(H,(y+h-pad)/sy)]
            if b[2]<=b[0] or b[3]<=b[1]:continue
            out.append(dict(label=p[0],kind=p[1],text=token,confidence=conf,bbox_px=b,
                            word_bbox_px=b,search_bbox_px=search,source=source,psm=mode,
                            appearance=metadata or {}))
    return out

def appearance_candidates(image,expected,geometry,max_regions=32,max_crops=80):
    im=image.convert("RGB");candidates=[];attempts=[];count=0
    for q in corner_windows(im,geometry,max_regions):
        rgb=np.asarray(im.crop(q));gray=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
        for peak,mask in hue_masks(rgb):
            for b in glyph_groups(mask):
                if count>=max_crops:return dict(candidates=candidates,attempts=attempts,budget_exhausted=True)
                x,y,z,t=b;count+=1
                isolated=np.where(mask[y:t,x:z],0,255).astype("uint8")
                hits=read_marker(isolated,(q[0]+x,q[1]+y),expected,"hue_mask_ocr",q,{"hue_peak_opencv":peak,"crop_box":[q[0]+x,q[1]+y,q[0]+z,q[1]+t]})
                attempts.append(dict(source="hue_mask_ocr",window=q,local_bbox=b,hue_peak=peak,hits=len(hits)));candidates+=hits
        for b in bright_patches(gray):
            if count>=max_crops:return dict(candidates=candidates,attempts=attempts,budget_exhausted=True)
            x,y,z,t=b;count+=1
            patch=gray[y:t,x:z]
            meta={"patch_bbox":[q[0]+x,q[1]+y,q[0]+z,q[1]+t]}
            hits=read_marker(patch,(q[0]+x,q[1]+y),expected,"bright_patch_ocr",q,meta)
            isolated=patch_ink(patch)
            if isolated is not None:
                ib,pixels=isolated
                hits+=read_marker(pixels,(q[0]+x+ib[0],q[1]+y+ib[1]),expected,"bright_patch_ocr",q,
                                  dict(meta,transform="interior_dark_ink",ink_bbox=ib))
            attempts.append(dict(source="bright_patch_ocr",window=q,local_bbox=b,hits=len(hits)));candidates+=hits
    return dict(candidates=candidates,attempts=attempts,budget_exhausted=False)


def review_appearance_aware(image,expected,geometry,baseline=None,scale_result=None):
    """Preserve a complete nonoverlapping native set; expand only if incomplete.

    This is an opt-in candidate review interface, not a strict proposal.
    The native set can still be wrong: completeness is not verification.
    """
    from panel_labels import detect_labels
    from panel_scale_labels import detect_scale_aware,mapped,fuse
    im=image.convert("RGB")
    native=baseline if baseline is not None else detect_labels(im,expected,geometry,local_budget=12)
    b=native["candidates"];ids=[v["label"] for v in b]
    nonoverlap=all(box_iou(a["bbox_px"],c["bbox_px"])<=.30 for i,a in enumerate(b) for c in b[i+1:])
    if set(ids)==set(expected) and len(ids)==len(expected) and nonoverlap:
        return dict(strategy="preserve_complete_native",priorities=b,pool=b,
                    appearance=None,status="review_required",downstream_eligible=False)
    scale=scale_result if scale_result is not None else detect_scale_aware(im,expected,geometry,baseline=native)
    appearance=appearance_candidates(im,expected,geometry)
    pool=scale["candidate_pool"]+[mapped(v,im.size,im.size,"appearance") for v in appearance["candidates"]]
    fusion=fuse(expected,pool)
    priorities=[x["groups"][x["priority"]]["representative"] for x in fusion["labels"].values() if x["priority"] is not None]
    return dict(strategy="appearance_fallback",priorities=priorities,pool=pool,appearance=appearance,
                fusion=fusion,status="review_required",downstream_eligible=False)


def main():
    import argparse,json,hashlib
    from pathlib import Path
    from caption_compiler import compile_caption
    from panel_geometry import region_proposals
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("image",type=Path)
    p.add_argument("--caption-file",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    cap=compile_caption(a.caption_file.read_text(encoding="utf-8"))
    with Image.open(a.image) as im:r=review_appearance_aware(im,set(cap["expected_labels"]),region_proposals(im))
    r.update(image_sha256=hashlib.sha256(a.image.read_bytes()).hexdigest(),caption_evidence=cap)
    with a.output.open("x",encoding="utf-8") as f:json.dump(r,f,indent=2,ensure_ascii=False,allow_nan=False)

if __name__=="__main__":main()
