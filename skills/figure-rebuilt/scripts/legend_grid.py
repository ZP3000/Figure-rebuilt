"""Bounded multi-column legend proposals, using visible strokes and local text.

No roster-constrained OCR or order-based identity assignment. Native words are
independent candidates, not a substitute for missing visual ink.
"""
from __future__ import annotations
import math,re
import cv2,numpy as np
from PIL import Image
from panel_geometry import box_iou,contains

def native_lines(native,roi,image):
    if not native:return []
    b=native["bbox_pt"];sx,sy=native["page_to_crop_scale"];w,h=image.size
    if native["image_size"]!=[w,h]:return []
    out=[]
    for i,word in enumerate(native["words"]):
        if not word.get("upright",True):continue
        q=[max(0,math.floor((word["x0"]-b[0])*sx)),max(0,math.floor((word["top"]-b[1])*sy)),
           min(w,math.ceil((word["x1"]-b[0])*sx)),min(h,math.ceil((word["bottom"]-b[1])*sy))]
        if q[2]<=q[0] or q[3]<=q[1] or not contains(roi,q):continue
        a=np.asarray(image.crop(q).convert("RGB"))
        if (a.min(axis=2)<170).mean()<.04:continue
        out.append(dict(text=word["text"],bbox_px=q,confidence=100.,native_word_index=i))
    if not out:return []
    out.sort(key=lambda v:v["bbox_px"][0])
    centers=[(v["bbox_px"][1]+v["bbox_px"][3])/2 for v in out]
    if max(centers)-min(centers)>max(3,.35*(roi[3]-roi[1])):return []
    from plot_semantics import union
    return [dict(text=" ".join(v["text"] for v in out),bbox_px=union([v["bbox_px"] for v in out]),
                 confidence=100.,words=out,rotation=0,search_bbox_px=roi,source="native_pdf_word_projection")]

def horizontal_marks(image,plot):
    from plot_semantics import style_signature
    x,y,z,t=plot;w,h=z-x,t-y
    rgb=np.asarray(image.crop(plot).convert("RGB"));mask=(rgb.min(axis=2)<190).astype("uint8")
    k=max(7,round(.026*w))
    op=cv2.morphologyEx(mask,cv2.MORPH_OPEN,np.ones((1,k),np.uint8))
    _,_,stats,_=cv2.connectedComponentsWithStats(op,8)
    result=[]
    for a,b,c,d,n in stats[1:]:
        if not max(k,.045*w)<=c<=.18*w or d>max(4,.035*h) or a<3 or a+c>.96*w:continue
        # Re-expand vertically to include marker; avoid unrelated text.
        pad=max(2,round(.017*h))
        q=[int(x+a),int(max(y,y+b-pad)),int(x+a+c),int(min(t,y+b+d+pad))]
        sig=style_signature(np.asarray(image.convert("RGB")),q)
        if sig:result.append(dict(bbox_px=q,style=sig,stroke_bbox_px=[int(x+a),int(y+b),int(x+a+c),int(y+b+d)]))
    return result[:160] if len(result)<=160 else []

def grid_entries(image,plot,native=None):
    from plot_semantics import ocr_lines,union
    x,y,z,t=plot;w,h=z-x,t-y
    marks=horizontal_marks(image,plot);groups=[]
    for m in sorted(marks,key=lambda m:(m["bbox_px"][0],m["bbox_px"][1])):
        a=m["bbox_px"]
        g=[g for g in groups if all(abs(a[0]-q["bbox_px"][0])<=max(3,.014*w) and
          .60<=(a[2]-a[0])/(q["bbox_px"][2]-q["bbox_px"][0])<=1.7 for q in g)]
        if len(g)==1:g[0].append(m)
        else:groups.append([m])
    eligible=[]
    for g in groups:
        if not 2<=len(g)<=12:continue
        g.sort(key=lambda v:v["stroke_bbox_px"][1])
        centers=[(v["stroke_bbox_px"][1]+v["stroke_bbox_px"][3])/2 for v in g]
        gaps=np.diff(centers)
        if min(gaps)<max(6,.023*h) or max(gaps)>max(20,.16*h) or max(gaps)>1.6*min(gaps):continue
        eligible.append((g,centers,gaps))
    out=[]
    for g,centers,gaps in eligible:
        for j,m in enumerate(g):
            a,b,c,d=m["bbox_px"];cy=centers[j]
            half=min(gaps[max(0,j-1)],gaps[min(len(gaps)-1,j)])/2
            right=min(z-max(2,round(.01*w)),c+round(.24*w))
            # Other columns in the same row bound the right-side text.
            for other in marks:
                q=other["stroke_bbox_px"]
                if q[0]>c+2 and abs((q[1]+q[3])/2-cy)<=half: right=min(right,q[0]-1)
            roi=[c+1,max(y,math.floor(cy-half)),right,min(t,math.ceil(cy+half))]
            if roi[2]-roi[0]<7 or roi[3]-roi[1]<6:continue
            observations=[]
            # Use a narrower ROI, PSM 7 and 8, retaining literal alternatives.
            for mode,scale,binary in ((7,6.,False),(7,6.,True),(8,6.,False)):
                ls=ocr_lines(image,roi,psm=mode,max_scale=scale,binary=binary)
                if len(ls)==1 and ls[0]["confidence"]>=45:
                    observations.append(dict(ls[0],ocr_variant=[mode,scale,binary]))
            observations+=native_lines(native,roi,image)
            viable=[v for v in observations if re.search(r"[A-Za-z]",v["text"]) and
                    v["bbox_px"][0]-c<=max(10,.045*w) and len(v["text"])<=60]
            if not viable:continue
            # Do not resolve disagreeing readings by comparing against the roster.
            from series_semantics import canonical_code
            groups_text={}
            for v in viable:groups_text.setdefault(canonical_code(v["text"]),[]).append(v)
            best=max(viable,key=lambda v:v["confidence"])
            out.append(dict(text=best["text"],text_evidence=best,swatch=m,
                  entry_bbox_px=union([best["bbox_px"],m["bbox_px"]]),status="review_required",
                  detection_method="aligned_horizontal_stroke_grid",local_text_observations=viable,
                  text_conflict=len(groups_text)!=1))
    # A grid requires >=2 readable swatches; no arbitrary solitary stroke.
    return out if len(out)>=2 else []

def neutral_support(image,plot,entry,entries,lines):
    """Only a unique long nonhorizontal neutral component; no hatch claim."""
    if entry["swatch"]["style"]["kind"]!="neutral":return None
    gray=entry["swatch"]["style"]["gray"]
    if any(e is not entry and e["swatch"]["style"]["kind"]=="neutral" and abs(e["swatch"]["style"]["gray"]-gray)<=36 for e in entries):return None
    from plot_semantics import style_mask
    x,y,z,t=plot;w,h=z-x,t-y
    rgb=np.asarray(image.convert("RGB"));mask=style_mask(rgb,entry["swatch"]["style"])
    keep=np.zeros(mask.shape,bool);dx=max(4,round(.04*w));dy=max(4,round(.04*h))
    keep[y+dy:t-dy,x+dx:z-dx]=True
    for q in [v["bbox_px"] for v in lines]+[v["entry_bbox_px"] for v in entries]:
        a,b,c,d=q;keep[max(0,b-2):d+2,max(0,a-2):c+2]=False
    _,_,stats,_=cv2.connectedComponentsWithStats((mask&keep).astype("uint8"),8)
    parts=[]
    for a,b,c,d,n in stats[1:]:
        if c>=.30*w and d>=.045*h and c>=.8*d and n>=.25*c and n/(c*d)<.32:
            parts.append(dict(bbox_px=[int(a),int(b),int(a+c),int(b+d)],pixel_count=int(n)))
    if len(parts)!=1:return None
    return dict(**parts[0],style=entry["swatch"]["style"],components=parts,role="unique_neutral_stroke_candidate_not_curve_trace")
