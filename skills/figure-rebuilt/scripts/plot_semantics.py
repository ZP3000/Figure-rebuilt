"""V0.3 plot-side evidence: axes, legend symbols, style support.

No coordinate calibration, tick-value extraction, curve tracing or numerical
reconstruction. Every result is a review candidate. Source pixels are half-open.
"""
from __future__ import annotations
import math,re
import cv2,numpy as np
from PIL import Image,ImageOps
import pytesseract
from condition_parser import observations
from panel_geometry import contains,box_iou

def union(bs):
    return [min(b[0] for b in bs),min(b[1] for b in bs),max(b[2] for b in bs),max(b[3] for b in bs)]

def ocr_lines(image,box,rotation=0,psm=11,max_scale=3.,binary=False):
    """Recognize text within a known window; return original source boxes."""
    crop=image.crop(box).convert("RGB");w,h=crop.size
    if min(w,h)<5:return []
    v=crop.rotate(rotation,expand=True)
    scale=min(max_scale,max(1.,1100/max(v.size)))
    size=(max(1,round(v.width*scale)),max(1,round(v.height*scale)))
    sx,sy=size[0]/v.width,size[1]/v.height
    v=v.resize(size,Image.Resampling.LANCZOS)
    if binary:
        a=np.asarray(v.convert("L"))
        _,a=cv2.threshold(a,0,255,cv2.THRESH_BINARY|cv2.THRESH_OTSU)
        v=Image.fromarray(a).convert("RGB")
    v=ImageOps.expand(v,12,fill="white")
    try:d=pytesseract.image_to_data(v,config=f"--psm {psm}",output_type=pytesseract.Output.DICT,timeout=5)
    except RuntimeError:return []
    groups={}
    for i,t in enumerate(d["text"]):
        t=t.strip();conf=float(d["conf"][i])
        if not t or conf<30:continue
        x,y,bw,bh=[int(d[k][i]) for k in ("left","top","width","height")]
        a,c=max(0,(x-12)/sx),min(size[0]/sx,(x+bw-12)/sx)
        b,e=max(0,(y-12)/sy),min(size[1]/sy,(y+bh-12)/sy)
        if a>=c or b>=e:continue
        if rotation==90:q=[w-e,a,w-b,c]
        elif rotation==-90:q=[b,h-c,e,h-a]
        else:q=[a,b,c,e]
        q=[max(box[0],math.floor(q[0])+box[0]),max(box[1],math.floor(q[1])+box[1]),
           min(box[2],math.ceil(q[2])+box[0]),min(box[3],math.ceil(q[3])+box[1])]
        if q[2]<=q[0] or q[3]<=q[1]:continue
        key=tuple(d[k][i] for k in ("block_num","par_num","line_num"))
        groups.setdefault(key,[]).append(dict(text=t,bbox_px=q,confidence=conf))
    out=[]
    for words in groups.values():
        out.append(dict(text=" ".join(v["text"] for v in words),bbox_px=union([v["bbox_px"] for v in words]),
                        confidence=min(v["confidence"] for v in words),words=words,rotation=rotation,search_bbox_px=box))
    return out

def _strokes(mask,horizontal):
    h,w=mask.shape
    k=max(12,round(.40*(w if horizontal else h)))
    op=cv2.morphologyEx(mask.astype("uint8"),cv2.MORPH_OPEN,np.ones((1,k) if horizontal else (k,1),np.uint8))
    _,_,stats,_=cv2.connectedComponentsWithStats(op,8)
    out=[]
    for x,y,a,b,n in stats[1:]:
        if horizontal and a>=.45*w and b<=max(5,.025*h) or not horizontal and b>=.45*h and a<=max(5,.025*w):
            out.append([int(x),int(y),int(x+a),int(y+b)])
    return out

def frame_candidates(image,box):
    """Find intersecting bottom and left straight strokes; no axis numeric fit."""
    rgb=np.asarray(image.crop(box).convert("RGB"));h,w=rgb.shape[:2]
    if min(h,w)<40:return []
    mask=rgb.max(axis=2)<160
    hs=_strokes(mask,True);vs=_strokes(mask,False);out=[]
    for a in hs:
        for b in vs:
            x=round((b[0]+b[2]-1)/2);y=round((a[1]+a[3]-1)/2)
            if abs(x-a[0])>max(4,.035*w) or abs(y-b[3])>max(4,.035*h):continue
            if y<.45*h or x>.45*w or y-b[1]<.35*h:continue
            p=[x,b[1],a[2],y+1]
            if p[2]-p[0]<.4*w or p[3]-p[1]<.4*h:continue
            # Avoid treating micrograph or photograph borders as plot axes.
            inside=rgb[p[1]:p[3],p[0]:p[2]]
            white=(inside.min(axis=2)>235).mean()
            if white<.38:continue
            q=[p[0]+box[0],p[1]+box[1],p[2]+box[0],p[3]+box[1]]
            if any(box_iou(q,v["bbox_px"])>.90 for v in out):continue
            out.append(dict(bbox_px=q,white_fraction=float(white),
                            horizontal_stroke=[a[0]+box[0],a[1]+box[1],a[2]+box[0],a[3]+box[1]],
                            vertical_stroke=[b[0]+box[0],b[1]+box[1],b[2]+box[0],b[3]+box[1]]))
    return sorted(out,key=lambda v:(v["bbox_px"][1],v["bbox_px"][0],v["bbox_px"][2],v["bbox_px"][3]))

def axis_observations(lines,axis):
    out=[]
    for line in lines:
        s=line["text"];obs=observations(s)
        p=sorted({v["value"] for v in obs if v["kind"]=="property"})
        u=sorted({v["value"] for v in obs if v["kind"]=="unit"})
        if not p and not u and not re.search(r"\b(?:age|time|curing|exposure|sample|specimen|mixture|intensity|wavenumber|temperature|frequency|2theta)\b",s,re.I):continue
        if line["confidence"]<50:continue
        role="relative_candidate" if any(v["kind"]=="relative_quantity" for v in obs) or ("percent" in u and any(x.endswith("_strength") for x in p)) else "absolute_candidate" if any(x.endswith("_strength") for x in p) and set(u)&{"MPa","Pa","kPa","GPa"} else "unspecified"
        out.append(dict(axis=axis,text=s,properties=p,units=u,quantity_role=role,ocr=line,observations=obs))
    return out

def style_signature(rgb,box):
    """Simple solid color / neutral swatch evidence. Hatching not classified."""
    x,y,z,t=box;patch=rgb[y:t,x:z]
    if not patch.size:return None
    hsv=cv2.cvtColor(patch,cv2.COLOR_RGB2HSV)
    ink=patch.min(axis=2)<200
    if ink.sum()<5:return None
    colors=(hsv[:,:,1]>=80)&(hsv[:,:,2]>=60)&ink
    if colors.sum()>=max(5,.65*ink.sum()):
        hist=np.bincount(hsv[:,:,0][colors],minlength=180)
        smooth=sum(np.roll(hist,i) for i in range(-5,6));peak=int(smooth.argmax())
        if smooth[peak]<.80*colors.sum():return None
        return dict(kind="hue",hue=peak,tolerance=7)
    if colors.sum()>.10*ink.sum():return None
    vals=patch[ink].mean(axis=1)
    # Do not claim a neutral color if an internally patterned swatch.
    if np.std(vals)>35:return None
    return dict(kind="neutral",gray=round(float(np.median(vals))),tolerance=18)

def style_mask(rgb,sig):
    if sig["kind"]=="hue":
        a=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV);d=np.abs(a[:,:,0].astype("int16")-sig["hue"])
        return (np.minimum(d,180-d)<=sig["tolerance"])&(a[:,:,1]>=80)&(a[:,:,2]>=60)
    return (rgb.max(axis=2).astype(float)-rgb.min(axis=2)<=30)&(np.abs(rgb.mean(axis=2)-sig["gray"])<=sig["tolerance"])

def _swatch_rows(image,plot_box):
    """Detect compact, repeated colored swatches before OCR.

    A regular vertical alignment is only a legend hypothesis; actual
    text to the right is required. All candidates remain review evidence.
    """
    x,y,z,t=plot_box;w,h=z-x,t-y
    rgb=np.asarray(image.crop(plot_box).convert("RGB"))
    hsv=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV)
    mask=(hsv[:,:,1]>=80)&(hsv[:,:,2]>=60)
    _,_,stats,_=cv2.connectedComponentsWithStats(mask.astype("uint8"),8)
    boxes=[]
    for a,b,c,d,n in stats[1:]:
        if not(max(3,.012*w)<=c<=.13*w and 2<=d<=max(5,.065*h) and n>=5 and n<=.008*w*h):continue
        if n/(c*d)<.15 or a+c>.94*w:continue
        q=[int(x+a),int(y+b),int(x+a+c),int(y+b+d)]
        sig=style_signature(np.asarray(image.convert("RGB")),q)
        if sig and sig["kind"]=="hue":boxes.append(dict(bbox_px=q,style=sig))
    if len(boxes)>160:return []
    groups=[]
    for v in sorted(boxes,key=lambda v:(v["bbox_px"][0],v["bbox_px"][1])):
        a=v["bbox_px"];matches=[]
        for g in groups:
            if all(abs((a[0]+a[2]-b["bbox_px"][0]-b["bbox_px"][2])/2)<=max(3,.016*w) and
                   .20<=(a[2]-a[0])/(b["bbox_px"][2]-b["bbox_px"][0])<=5 for b in g):matches.append(g)
        if len(matches)==1:matches[0].append(v)
        else:groups.append([v])
    out=[]
    for g in groups:
        g=sorted(g,key=lambda v:v["bbox_px"][1])
        if not 2<=len(g)<=12:continue
        centers=[(v["bbox_px"][1]+v["bbox_px"][3])/2 for v in g]
        gaps=np.diff(centers)
        if min(gaps)<max(5,.023*h) or max(gaps)>max(16,.16*h):continue
        if max(gaps)>1.7*min(gaps) or centers[-1]-centers[0]>.75*h:continue
        # Keep at least 2 distinct hue candidates; identical colors
        # cannot disambiguate legend styles.
        peaks=[v["style"]["hue"] for v in g]
        if max(peaks)-min(peaks)<10:continue
        group=[]
        right_edge=max(v["bbox_px"][2] for v in g)
        for j,v in enumerate(g):
            a,b,c,d=v["bbox_px"];center=(b+d)/2
            half=min(gaps[max(0,j-1)],gaps[min(len(gaps)-1,j)])/2
            roi=[min(z,right_edge+1),max(y,math.floor(center-half)),max(right_edge+1,z-max(3,round(.012*w))),min(t,math.ceil(center+half))]
            if roi[2]-roi[0]<8 or roi[3]-roi[1]<6:continue
            ls=ocr_lines(image,roi,psm=7)
            if len(ls)!=1:continue
            line=ls[0]
            if line["confidence"]<50 or not re.search(r"[A-Za-z]",line["text"]):continue
            if line["bbox_px"][0]-right_edge>max(8,.055*w):continue
            group.append(dict(text=line["text"],text_evidence=line,swatch=v,
                         entry_bbox_px=union([line["bbox_px"],v["bbox_px"]]),status="review_required",
                         detection_method="aligned_color_swatches_local_ocr"))
        if len(group)>=2:out+=group
    return out

def legend_candidates(image,plot_box,lines,native=None):
    """Left-of-text swatches inside a plot only, preserve competing marks."""
    rgb=np.asarray(image.convert("RGB"));W,H=image.size;x,y,z,t=plot_box
    # Exclude recognized text from style support, including other legend words.
    mask=rgb.min(axis=2)<200
    for line in lines:
        a,b,c,d=line["bbox_px"];mask[b:d,a:c]=False
    out=[]
    for line in lines:
        a,b,c,d=line["bbox_px"];hh=d-b
        if not contains(plot_box,line["bbox_px"]) or hh<4 or line["confidence"]<50:continue
        if not re.search(r"[A-Za-z]",line["text"]) or re.fullmatch(r"\(?[a-zA-Z]\)?[.:]?",line["text"]):continue
        lo=max(x+2,a-round(4.5*hh));hi=a-max(1,round(.12*hh));top=max(y,b-round(.2*hh));bot=min(t,d+round(.2*hh))
        if hi-lo<4 or bot-top<3:continue
        patch=mask[top:bot,lo:hi]
        # Horizontal swatches can be detached dashes or filled rectangles.
        _,_,stats,_=cv2.connectedComponentsWithStats(patch.astype("uint8"),8)
        marks=[]
        for xx,yy,ww,ht,n in stats[1:]:
            if not(max(4,.65*hh)<=ww<=4*hh and 1<=ht<=1.3*hh and n>=4):continue
            q=[lo+int(xx),top+int(yy),lo+int(xx+ww),top+int(yy+ht)]
            if a-q[2]>.95*hh or abs((q[1]+q[3])/2-(b+d)/2)>.55*hh:continue
            sig=style_signature(rgb,q)
            if sig:marks.append(dict(bbox_px=q,style=sig))
        if len(marks)!=1:continue
        m=marks[0];out.append(dict(text=line["text"],text_evidence=line,swatch=m,
                    entry_bbox_px=union([line["bbox_px"],m["bbox_px"]]),status="review_required"))
    # Recover OCR-missed legend entries from repeated color swatches.
    # Keep ambiguous different-text observations on the same swatch;
    # the resolver must not silently choose between them.
    for v in _swatch_rows(image,plot_box):
        if not any(v["text"]==q["text"] and box_iou(v["swatch"]["bbox_px"],q["swatch"]["bbox_px"])>.35 for q in out):
            out.append(v)
    from legend_grid import grid_entries
    from series_semantics import canonical_code
    for v in grid_entries(image,plot_box,native):
        overlapping=[q for q in out if box_iou(v["swatch"]["bbox_px"],q["swatch"]["bbox_px"])>.30 or
                     box_iou(v["text_evidence"]["bbox_px"],q["text_evidence"]["bbox_px"])>.50]
        same=[q for q in overlapping if canonical_code(v["text"])==canonical_code(q["text"])]
        if len(same)==1 and len(overlapping)==1 and not v.get("text_conflict"):
            same[0]["local_text_observations"]=v["local_text_observations"]
        elif not overlapping:
            # Preserve candidates with competing readings, but do not
            # grant them style corroboration.
            out.append(v)
        else:
            # Preserve contradictory OCR; never choose via known specimen list.
            for q in overlapping:q["competing_grid_readings"]=[v]
    # A native word can corroborate an existing localized OCR observation.
    # It must be wholly inside a bounded window and have visible ink.
    if native:
        from legend_grid import native_lines
        for v in out:
            a,b,c,d=v["text_evidence"]["bbox_px"]
            pad=max(2,round(.20*(d-b)))
            roi=[max(x,a-pad),max(y,b-pad),min(z,c+pad),min(t,d+pad)]
            for n in native_lines(native,roi,image):
                if box_iou(n["bbox_px"],v["text_evidence"]["bbox_px"])<.40:continue
                if canonical_code(n["text"])==canonical_code(v["text"]):
                    v.setdefault("local_text_observations",[]).append(n)
                else:
                    v.setdefault("competing_grid_readings",[]).append(dict(text=n["text"],local_text_observations=[n]))
    # Suppress style support when text disagreement is explicit.
    # Remove all legend rows and words from plot data-support search. Neutral
    # styles cannot distinguish black axes/text from black data; abstain.
    interior=np.zeros((H,W),bool)
    dx=max(3,round(.035*(z-x)));dy=max(3,round(.035*(t-y)))
    interior[y+dy:t-dy,x+dx:z-dx]=True
    for line in lines:
        a,b,c,d=line["bbox_px"];interior[max(0,b-2):min(H,d+2),max(0,a-2):min(W,c+2)]=False
    for v in out:
        a,b,c,d=v["entry_bbox_px"];interior[max(0,b-2):min(H,d+2),max(0,a-2):min(W,c+2)]=False
    for v in out:
        sig=v["swatch"]["style"]
        v["series_style_evidence"]=None;v["reason"]="neutral_or_unresolved_style"
        if v.get("competing_grid_readings") or v.get("text_conflict"):
            v["reason"]="competing_legend_readings";continue
        from marker_style import marker_support
        markers=marker_support(image,plot_box,v,out,lines)
        if markers:
            v["series_style_evidence"]=markers
            v["reason"]="isolated_marker_shape_candidate"
            continue
        if sig["kind"]!="hue":
            from legend_grid import neutral_support
            support=neutral_support(image,plot_box,v,out,lines)
            if support:
                v["series_style_evidence"]=support
                v["reason"]="unique_neutral_stroke_candidate"
            continue
        clashes=[q for q in out if q is not v and q["swatch"]["style"]["kind"]=="hue" and
                  min(abs(sig["hue"]-q["swatch"]["style"]["hue"]),180-abs(sig["hue"]-q["swatch"]["style"]["hue"]))<=14]
        if clashes:v["reason"]="nonunique_legend_color";continue
        support=style_mask(rgb,sig)&interior
        yy,xx=np.where(support)
        # Not a traced data series. Only locate evidence that the same
        # color exists elsewhere in the plotting interior.
        if len(xx)>=20 and max(xx)-min(xx)>=.08*(z-x):
            v["series_style_evidence"]=dict(pixel_count=len(xx),bbox_px=[int(xx.min()),int(yy.min()),int(xx.max()+1),int(yy.max()+1)],style=sig)
            v["reason"]="distinct_hue_in_plot_interior"
        else:v["reason"]="no_spatial_color_support"
    return out

def inspect_plot(image,box,native=None):
    frames=frame_candidates(image,box)
    result=dict(panel_bbox_px=box,frame_candidates=frames,axes=[],legend_entries=[],status="review_required",numeric_data_extracted=False)
    if len(frames)!=1:
        result["reason"]="missing_or_competing_plot_frames";return result
    p=frames[0]["bbox_px"];x,y,z,t=p;a,b,c,d=box
    # Restrict axis OCR to outside the frame; interior labels are not axes.
    result["x_axis_text"]=[]
    if d-t>=5:
        result["x_axis_text"]=ocr_lines(image,[x,t,z,d])
        result["axes"]+=axis_observations(result["x_axis_text"],"x")
    if x-a>=5:
        for rot in (90,-90):result["axes"]+=axis_observations(ocr_lines(image,[a,y,x,t],rot,6),"y")
    lines=ocr_lines(image,p)
    result["legend_entries"]=legend_candidates(image,p,lines,native)
    result["interior_text"]=lines
    result["reason"]="plot_evidence_candidates"
    return result
