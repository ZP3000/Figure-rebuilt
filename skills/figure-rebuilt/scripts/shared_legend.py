"""Detached legend-band evidence and slanted category text candidates.

No hatch-to-bar ownership inference. Fingerprints preserve the swatch
appearance for later matching. A shared band is not automatically a legend.
"""
from __future__ import annotations
import cv2,numpy as np,math,re
from PIL import Image
from series_semantics import duration,code_match

def fingerprint(image,b):
    rgb=np.asarray(image.crop(b).convert("RGB"))
    g=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
    if g.size==0:return None
    # Native pattern pixels, no claim of hatch classification or invariance.
    inner=g[1:-1,1:-1] if min(g.shape)>4 else g
    ink=(inner<160).astype("uint8")
    return dict(ink_fraction=float(ink.mean()),row_ink_fraction=[float(x) for x in ink.mean(axis=1)],
                column_ink_fraction=[float(x) for x in ink.mean(axis=0)],
                native_size=[g.shape[1],g.shape[0]],role="unclassified_swatch_texture")

def band_entries(image,box):
    from plot_semantics import ocr_lines
    x,y,z,t=box;w,h=z-x,t-y
    if h<5 or w<6*h:return []
    rgb=np.asarray(image.crop(box).convert("RGB"));mask=(rgb.min(axis=2)<190).astype("uint8")
    # Horizontal line or filled swatch. Connected contour includes outline;
    # no inference from a patch with multiple detached glyph components.
    cs,_=cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    marks=[]
    for c in cs:
        a,b,cw,ch=cv2.boundingRect(c)
        if not max(8,.012*w)<=cw<=.065*w or not 3<=ch<=.95*h or cw/ch<1.6:continue
        q=[x+a,y+b,x+a+cw,y+b+ch]
        marks.append(q)
    marks.sort(key=lambda q:q[0])
    if not 2<=len(marks)<=16:return []
    # Group only if baselines and swatch sizes agree.
    cy=[(q[1]+q[3])/2 for q in marks]
    widths=[q[2]-q[0] for q in marks]
    if max(cy)-min(cy)>max(3,.30*h) or max(widths)>2*min(widths):return []
    out=[]
    for j,q in enumerate(marks):
        right=marks[j+1][0]-1 if j+1<len(marks) else z
        roi=[q[2]+1,y,right,t]
        if roi[2]-roi[0]<8:continue
        hits=[]
        for binary in (False,True):
            ls=ocr_lines(image,roi,psm=7,max_scale=6,binary=binary)
            if len(ls)!=1 or ls[0]["confidence"]<55:continue
            d=duration(ls[0]["text"])
            if d:hits.append((d,ls[0]))
        if not hits or len({d["hours"] for d,l in hits})!=1:continue
        d,l=max(hits,key=lambda v:v[1]["confidence"])
        out.append(dict(text=l["text"],duration=d,text_evidence=l,swatch_bbox_px=q,
                    texture=fingerprint(image,q),status="review_required",ownership="unresolved"))
    complete=len(out)==len(marks) and len({v["duration"]["hours"] for v in out})==len(out)
    for v in out:v["band_complete"]=complete
    return out if len(out)>=2 else []

def slanted_categories(image,roi,codes):
    """Detect exact roster labels in a rotated x-band. No fuzzy correction."""
    from plot_semantics import ocr_lines
    if len(codes)==0:return []
    a,b,c,d=roi;w,h=c-a,d-b
    if min(w,h)<8:return []
    rgb=np.asarray(image.crop(roi).convert("RGB"))
    out=[]
    for angle in (-45,45):
        M=cv2.getRotationMatrix2D((w/2,h/2),angle,1)
        nw=math.ceil(abs(M[0,0])*w+abs(M[0,1])*h)
        nh=math.ceil(abs(M[1,0])*w+abs(M[1,1])*h)
        M[0,2]+=(nw-w)/2;M[1,2]+=(nh-h)/2
        rot=cv2.warpAffine(rgb,M,(nw,nh),flags=cv2.INTER_CUBIC,borderValue=(255,255,255))
        inv=cv2.invertAffineTransform(M)
        observations=[]
        for binary in (False,True):
            observations+=ocr_lines(Image.fromarray(rot),[0,0,nw,nh],psm=11,max_scale=4,binary=binary)
        for line in observations:
            for word in line["words"]:
                if word["confidence"]<60:continue
                code=code_match(word["text"],codes)
                if code is None:continue
                x,y,z,t=word["bbox_px"]
                pts=np.array([[x,y],[z,y],[z,t],[x,t]],float)
                pts=pts@inv[:,:2].T+inv[:,2]+[a,b]
                q=[math.floor(pts[:,0].min()),math.floor(pts[:,1].min()),
                   math.ceil(pts[:,0].max()),math.ceil(pts[:,1].max())]
                # Reject boxes whose projection exceeds the source band.
                if q[0]<a or q[1]<b or q[2]>c or q[3]>d:continue
                out.append(dict(text=word["text"],specimen_code=code,bbox_px=q,confidence=word["confidence"],
                                rotation=angle,source_polygon_px=pts.tolist(),search_bbox_px=roi))
    # Competing spatial identities are not accepted as categories.
    from panel_geometry import box_iou
    stable=[v for v in out if not any(q["specimen_code"]!=v["specimen_code"] and box_iou(v["bbox_px"],q["bbox_px"])>.25 for q in out)]
    dedup=[]
    for v in sorted(stable,key=lambda v:-v["confidence"]):
        if not any(q["specimen_code"]==v["specimen_code"] and box_iou(q["bbox_px"],v["bbox_px"])>.45 for q in dedup):dedup.append(v)
    return dedup
