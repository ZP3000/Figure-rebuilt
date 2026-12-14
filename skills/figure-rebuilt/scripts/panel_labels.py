"""Panel label observation engine. Preserve competing identities and provenance."""
import re
from PIL import Image
TOKEN=re.compile(r"^(?:\(([a-z])\)|([a-z])[.)]|([A-Z]))$",re.I)
ATTACHED=re.compile(r"^\(([a-z])\)(?=\d)",re.I)

def token_label(token):
    token=token.strip()
    m=TOKEN.fullmatch(token)
    if m:
        if m[3] and not token.isupper():return None
        return next(x.lower() for x in m.groups() if x), "bare" if m[3] else "marked"
    m=ATTACHED.match(token)
    if m:return m[1].lower(),"attached"
    return None

def detect(image,expected,confidence=65):
    import pytesseract
    from panel_layout import ocr_label_evidence as legacy_ocr_label_evidence,_bbox_iou
    selected,old=legacy_ocr_label_evidence(image,expected,confidence)
    # Keep proven legacy result intact when all explicit labels were recovered.
    if len(selected)==len(expected) and {v["label"] for v in selected}==set(expected) and all(v["explicit_parentheses"] for v in selected):
        return selected,old
    w,h=image.size;hits=list(old["all_hits"])
    for scale,mode in ((2,11),(4,11),(3,6),(3,12)):
        if w*h*scale*scale>25_000_000:continue
        im=image.resize((w*scale,h*scale),Image.Resampling.LANCZOS)
        d=pytesseract.image_to_data(im,config=f"--psm {mode}",output_type=pytesseract.Output.DICT)
        for i,t in enumerate(d["text"]):
            p=token_label(t)
            if not p or p[0] not in expected or float(d["conf"][i])<confidence:continue
            x,y,bw,bh=(int(d[k][i]) for k in ("left","top","width","height"))
            if p[1]=="attached":bw=max(1,round(bw*3/len(t)))
            b=[x//scale,y//scale,min(w,(x+bw+scale-1)//scale),min(h,(y+bh+scale-1)//scale)]
            if b[2]<=b[0] or b[3]<=b[1]:continue
            hits.append(dict(label=p[0],bbox_px=b,text=t,confidence=float(d["conf"][i]),scale=scale,source="local_ocr_candidate",explicit_parentheses=p[1]!="bare",token_style=p[1]))
    clusters=[]
    for v in sorted(hits,key=lambda x:(x["explicit_parentheses"],x["confidence"]),reverse=True):
        c=next((c for c in clusters if c[0]["label"]==v["label"] and _bbox_iou(c[0]["bbox_px"],v["bbox_px"])>=.3),None)
        if c is None:clusters.append([v])
        else:c.append(v)
    chosen=[];excluded=[]
    for label in sorted(expected):
        group=[c for c in clusters if c[0]["label"]==label]
        marked=[c for c in group if c[0]["explicit_parentheses"]]
        for c in group:
            if marked and c not in marked:
                excluded.append(dict(c[0],reason="marked_token_preferred"))
            else:chosen.append(dict(c[0],observations=c))
    return chosen,dict(all_hits=hits,excluded=excluded)


def detect_labels(image, expected, geometry, local_budget=12):
    """Candidate pool with geometry-conditioned local OCR and glyph evidence."""
    import pytesseract
    from panel_geometry import box_iou
    from panel_glyphs import match_glyph_group
    selected,audit=detect(image,expected)
    observations=list(audit["all_hits"])
    if len(selected)==len(expected) and len({v["label"] for v in selected})==len(expected) and all(v["explicit_parentheses"] for v in selected):
        return dict(candidates=selected,all_observations=observations,status="complete_marked_set",excluded=audit["excluded"])
    w,h=image.size
    rois=[]
    for b in geometry["dense_cores"]+geometry["structural_cores"]+geometry["gutter_regions"]:
        x,y,z,t=b
        # Search both top-left and bottom-center label positions, with padding.
        for q in ([max(0,x-35),max(0,y-25),min(w,x+max(40,int(.15*(z-x)))),min(h,y+max(25,int(.12*(t-y))))],
                  [max(0,(x+z)//2-35),max(0,t-15),min(w,(x+z)//2+35),min(h,t+35)]):
            if q[2]>q[0] and q[3]>q[1] and not any(box_iou(q,v)>.5 for v in rois):rois.append(q)
    for x,y,z,t in rois[:local_budget]:
        crop=image.crop((x,y,z,t))
        pad=10;scale=5
        canvas=Image.new("RGB",(crop.width+2*pad,crop.height+2*pad),"white");canvas.paste(crop,(pad,pad))
        canvas=canvas.resize((canvas.width*scale,canvas.height*scale),Image.Resampling.LANCZOS)
        d=pytesseract.image_to_data(canvas,config="--psm 7",output_type=pytesseract.Output.DICT)
        for i,token in enumerate(d["text"]):
            p=token_label(token)
            if not p or p[0] not in expected or float(d["conf"][i])<65:continue
            a,b,bw,bh=(int(d[k][i]) for k in ("left","top","width","height"))
            if p[1]=="attached":bw=max(1,round(bw*3/len(token)))
            q=[max(0,x+a//scale-pad),max(0,y+b//scale-pad),min(w,x+(a+bw+scale-1)//scale-pad),min(h,y+(b+bh+scale-1)//scale-pad)]
            if q[2]<=q[0] or q[3]<=q[1]:continue
            observations.append(dict(label=p[0],bbox_px=q,text=token,confidence=float(d["conf"][i]),source="local_region_ocr",explicit_parentheses=p[1]!="bare",token_style=p[1]))
    glyph=match_glyph_group(image,expected,geometry)
    for v in glyph["candidates"]:observations.append(dict(v,explicit_parentheses=False))
    clusters=[]
    for v in sorted(observations,key=lambda q:(q["explicit_parentheses"],q.get("confidence") or 0),reverse=True):
        c=next((c for c in clusters if c[0]["label"]==v["label"] and box_iou(c[0]["bbox_px"],v["bbox_px"])>=.25),None)
        if c is None:clusters.append([v])
        else:c.append(v)
    pool=[];excluded=[]
    for name in sorted(expected):
        group=[c for c in clusters if c[0]["label"]==name]
        explicit=[c for c in group if c[0]["explicit_parentheses"]]
        for c in group:
            if explicit and c not in explicit:excluded.append(c[0])
            else:pool.append(dict(c[0],observations=c))
    return dict(candidates=pool,all_observations=observations,excluded=excluded,glyph_evidence=glyph,status="candidate_pool")
