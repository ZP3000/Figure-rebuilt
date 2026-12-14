"""Geometry-derived local label evidence; no corpus or gold dependency.
Derived from v03_source_audit_followup experiments. All boxes are source
top-left pixel coordinates. Local OCR is discovery, not independent proof.
"""
import math
import numpy as np
import cv2
import pytesseract
from PIL import Image, ImageOps
from panel_labels import token_label
from panel_geometry import box_iou

def windows(im,g):
    W,H=im.size;out=[]
    def add(b,kind):
        q=[max(0,math.floor(b[0])),max(0,math.floor(b[1])),min(W,math.ceil(b[2])),min(H,math.ceil(b[3]))]
        if q[2]-q[0]<12 or q[3]-q[1]<8:return
        if any(box_iou(q,r['bbox_native'])>=.75 for r in out):return
        out.append(dict(bbox_native=q,kind=kind))
    # Prefer small image-only regions and avoid an enclosing parent figure.
    for x,y,z,t in sorted(g['gutter_regions'],key=lambda b:(b[2]-b[0])*(b[3]-b[1])):
        w,h=z-x,t-y
        if w<.12*W or h<.08*H or (w>.94*W and h>.94*H):continue
        add([x-.025*w,y-.025*h,x+.20*w,y+.13*h],'gutter_top_left')
        add([x+.10*w,t-.15*h,z-.10*w,t+.025*h],'gutter_bottom_band')
    for x,y,z,t in g['structural_cores']+g['dense_cores']:
        w,h=z-x,t-y
        if w<.10*W or h<.08*H:continue
        add([x-.025*w,y-.025*h,x+.22*w,y+.16*h],'core_top_left')
        add([x-.32*w,y-.18*h,x+.10*w,y+.035*h],'core_external_top_left')
        add([x+.08*w,t-.015*h,z-.08*w,t+.24*h],'core_external_bottom_band')
    return out[:36]

def views(crop):
    a=np.asarray(ImageOps.autocontrast(crop.convert('L')))
    yield 'contrast',a
    # Remove only long lines from a thresholded view, preserving the
    # unmodified contrast view and all provenance for review.
    _,ink=cv2.threshold(a,0,255,cv2.THRESH_BINARY_INV|cv2.THRESH_OTSU)
    h,w=ink.shape
    if ink.mean()>100:return
    horizontal=cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((1,max(12,round(.70*w))),np.uint8))
    vertical=cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((max(12,round(.80*h)),1),np.uint8))
    lines=cv2.bitwise_or(horizontal,vertical)
    if lines.any():
        clean=cv2.bitwise_and(ink,cv2.bitwise_not(lines))
        yield 'long_line_suppressed',255-clean

def local_ocr(im,roi,expected):
    q=roi['bbox_native'];crop=im.crop(q);out=[]
    for variant,a in views(crop):
        scale=min(6,120/a.shape[0])
        v=Image.fromarray(a).resize((max(1,round(a.shape[1]*scale)),max(1,round(a.shape[0]*scale))),Image.Resampling.LANCZOS)
        sx,sy=v.width/crop.width,v.height/crop.height
        padded=ImageOps.expand(v,12,fill=255)
        for mode in (7,11):
            try:d=pytesseract.image_to_data(padded,config=f'--psm {mode}',output_type=pytesseract.Output.DICT,timeout=2)
            except RuntimeError:continue
            for i,token in enumerate(d['text']):
                p=token_label(token)
                if not p or p[0] not in expected or float(d['conf'][i])<35:continue
                x,y,w,h=[int(d[k][i]) for k in ('left','top','width','height')]
                box=[q[0]+(x-12)/sx,q[1]+(y-12)/sy,q[0]+(x+w-12)/sx,q[1]+(y+h-12)/sy]
                box=[max(q[0],box[0]),max(q[1],box[1]),min(q[2],box[2]),min(q[3],box[3])]
                word=box[:]
                if p[1]=='attached':box[2]=box[0]+(box[2]-box[0])*p[2]/len(token.strip())
                if box[2]<=box[0] or box[3]<=box[1]:continue
                out.append(dict(label=p[0],kind=p[1],text=token,confidence=float(d['conf'][i]),bbox_px=box,word_bbox_px=word,search_bbox_px=q,source="region_local_ocr",window_kind=roi['kind'],transform=variant,psm=mode))
    return out

def component_ocr(im,expected,geometry):
    out=[]
    for roi in windows(im,geometry):
        if roi['kind'] not in ('gutter_top_left','core_external_top_left','core_top_left'):continue
        q=roi['bbox_native'];a=np.asarray(ImageOps.autocontrast(im.crop(q).convert('L')))
        h,w=a.shape
        _,ink=cv2.threshold(a,0,255,cv2.THRESH_BINARY_INV|cv2.THRESH_OTSU)
        if ink.mean()>100:continue
        _,_,stats,_=cv2.connectedComponentsWithStats(ink,8)
        comps=[list(map(int,s)) for s in stats[1:] if s[4]>=3]
        if len(comps)>160:continue
        proposals=[]
        # Search glyph-like components and a small adjacent dot. A dot
        # must lie near the baseline and to the right of the main stroke.
        for x,y,bw,bh,area in comps:
            if not (5<=bh<=.65*h and .20<=bw/bh<=1.20 and .08<=area/(bw*bh)<=.90):continue
            for xx,yy,ww,hh,aa in comps:
                if not (0<=xx-x-bw<=.65*bh and .08*bh<=hh<=.45*bh and .08*bh<=ww<=.45*bh):continue
                if abs((yy+hh)-(y+bh))>.22*bh:continue
                b=[x,min(y,yy),xx+ww,max(y+bh,yy+hh)]
                if b not in proposals:proposals.append(b)
        for b in proposals[:12]:
            x,y,z,t=b;p=a[y:t,x:z]
            v=Image.fromarray(p).resize((max(1,round(80*p.shape[1]/p.shape[0])),80),Image.Resampling.LANCZOS)
            v=ImageOps.expand(v,16,fill=255)
            for mode in (7,10):
                try:d=pytesseract.image_to_data(v,config=f'--psm {mode}',output_type=pytesseract.Output.DICT,timeout=2)
                except RuntimeError:continue
                for token,conf in zip(d['text'],d['conf']):
                    p=token_label(token)
                    if not p or p[0] not in expected or p[1]!='explicit' or not token.strip().endswith('.') or float(conf)<65:continue
                    out.append(dict(label=p[0],kind='explicit',text=token,confidence=float(conf),bbox_px=[x+q[0],y+q[1],z+q[0],t+q[1]],search_bbox_px=q,window_kind=roi['kind'],psm=mode,source='component_dot_ocr'))
    return out
