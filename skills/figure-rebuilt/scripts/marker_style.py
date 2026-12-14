"""Isolated marker evidence for scatter-style series, never curve tracing.

Supports filled square, triangle, circle candidates at adequate native
resolution. Connected line+marker swatches, tiny or outlined glyphs and
competing same-shape series abstain.
"""
from __future__ import annotations
import cv2
import numpy as np

def classify(mask):
    mask=np.asarray(mask,dtype="uint8")
    if min(mask.shape)<7:return None
    cs,_=cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    if len(cs)!=1:return None
    c=cs[0];x,y,w,h=cv2.boundingRect(c)
    if min(w,h)<7 or not .72<=w/h<=1.38:return None
    area=cv2.contourArea(c);per=cv2.arcLength(c,True)
    if not per or area<20:return None
    poly=cv2.approxPolyDP(c,.035*per,True)
    extent=area/(max(1,w-1)*max(1,h-1))
    if not cv2.isContourConvex(poly):return None
    fill=mask[y:y+h,x:x+w].mean()
    if len(poly)==3 and .32<=extent<=.68 and fill>=.38:shape="triangle"
    elif len(poly)==4 and extent>=.80 and fill>=.80:shape="square"
    elif len(poly)>=5 and .62<=extent<=.86 and 4*np.pi*area/per**2>=.72 and fill>=.62:shape="circle"
    else:return None
    return dict(shape=shape,size=[int(w),int(h)],extent=float(extent),fill=float(fill))

def mark_signature(image,entry):
    from plot_semantics import style_mask
    sig=entry["swatch"]["style"];box=entry["swatch"]["bbox_px"]
    rgb=np.asarray(image.crop(box).convert("RGB"))
    q=classify(style_mask(rgb,sig))
    if q:return dict(q,base_style=sig)
    return None

def similar_style(a,b):
    if a["kind"]!=b["kind"]:return False
    if a["kind"]=="hue":
        d=abs(a["hue"]-b["hue"]);return min(d,180-d)<=a["tolerance"]+b["tolerance"]
    return abs(a["gray"]-b["gray"])<=a["tolerance"]+b["tolerance"]

def marker_support(image,plot,entry,entries,lines):
    sig=mark_signature(image,entry)
    if sig is None:return None
    competitors=[e for e in entries if e is not entry and similar_style(e["swatch"]["style"],sig["base_style"])]
    if not competitors:return None  # only use shape fallback for color collisions
    for other in competitors:
        q=mark_signature(image,other)
        if q is None or q["shape"]==sig["shape"]:return None
    from plot_semantics import style_mask
    rgb=np.asarray(image.convert("RGB"))
    x,y,z,t=plot;w,h=z-x,t-y
    keep=np.zeros(rgb.shape[:2],bool)
    dx=max(3,round(.04*w));dy=max(3,round(.04*h))
    keep[y+dy:t-dy,x+dx:z-dx]=True
    for b in [l["bbox_px"] for l in lines]+[e["entry_bbox_px"] for e in entries]:
        a,b,c,d=b
        keep[max(0,b-2):d+2,max(0,a-2):c+2]=False
    mask=(style_mask(rgb,sig["base_style"])&keep).astype("uint8")
    _,_,stats,_=cv2.connectedComponentsWithStats(mask,8)
    parts=[]
    for a,b,c,d,n in stats[1:]:
        if not .65*sig["size"][0]<=c<=1.45*sig["size"][0] or not .65*sig["size"][1]<=d<=1.45*sig["size"][1]:continue
        q=classify(mask[b:b+d,a:a+c])
        if q and q["shape"]==sig["shape"]:
            parts.append(dict(bbox_px=[int(a),int(b),int(a+c),int(b+d)],pixel_count=int(n),shape=q))
    if not 3<=len(parts)<=300:return None
    box=[min(p["bbox_px"][0] for p in parts),min(p["bbox_px"][1] for p in parts),
         max(p["bbox_px"][2] for p in parts),max(p["bbox_px"][3] for p in parts)]
    if box[2]-box[0]<.15*w:return None
    return dict(bbox_px=box,components=parts,pixel_count=sum(p["pixel_count"] for p in parts),
                marker_signature=sig,style=sig["base_style"],role="isolated_marker_shape_candidate")
