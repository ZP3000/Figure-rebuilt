"""Review-only baseline-aligned bar texture proposals.

Compare *local appearance* to detached legend swatches, never use bar
order, count of legend entries, numerical y values, or a specimen roster
to infer an absent style. Unknown styles and competing distances abstain.
"""
from __future__ import annotations
import numpy as np
import cv2

def descriptor(p):
    if min(p.shape)<3:return None
    a=p.astype(float)/255
    # Quantized local luminance distribution and directional differences.
    hist=np.histogram(a,bins=[0,.15,.35,.55,.75,.90,1.001])[0].astype(float)
    hist/=hist.sum()
    def diff(dx,dy):
        h,w=a.shape
        if dx==1 and dy==-1:return np.abs(a[1:,:-1]-a[:-1,1:]).mean()
        return np.abs(a[dy:h,dx:w]-a[:h-dy,:w-dx]).mean()
    return np.r_[hist,[diff(1,0),diff(0,1),diff(1,1),diff(1,-1)]]

def distance(a,b):
    return float(.5*np.abs(a[:6]-b[:6]).sum()+.75*np.abs(a[6:]-b[6:]).sum())

def swatch_model(gray,b):
    x,y,z,t=b
    a=gray[y+1:t-1,x+1:z-1]
    return descriptor(a)

def runs(a):
    d=np.diff(np.r_[False,a,False].astype(int))
    return list(zip(np.where(d==1)[0],np.where(d==-1)[0]))

def bar_patches(gray,plot):
    """Find repeated narrow ink intervals near baseline; sample only interior.
    White outlined bars with separated edges intentionally remain unresolved.
    """
    x,y,z,t=plot;w=z-x;h=t-y
    if min(w,h)<60:return []
    bottom=t-max(2,round(.008*h))
    band=max(6,round(.035*h))
    a=gray[bottom-band:bottom,x+2:z-2]
    if not a.size:return []
    cols=(a<175).sum(0)>=max(2,round(.25*band))
    rs=runs(cols)
    good=[(int(l+x+2),int(r+x+2)) for l,r in rs if 4<=r-l<=.09*w]
    if len(good)<4:return []
    widths=[r-l for l,r in good];med=float(np.median(widths))
    result=[]
    for l,r in good:
        if not .65*med<=r-l<=1.5*med:continue
        # Verify ink at both edges for at least a modest depth. This is
        # not the top edge or a data value, only a pattern sampling window.
        depth=max(12,round(.10*h))
        if bottom-depth<y+3:continue
        p=gray[bottom-depth:bottom,l:r]
        if min((p[:,0]<210).mean(),(p[:,-1]<210).mean())<.65:continue
        inner=p[:,1:-1]
        if inner.shape[1]<3:continue
        # Two disjoint subwindows must agree on the same style.
        halves=[inner[:len(inner)//2],inner[len(inner)//2:]]
        ds=[descriptor(q) for q in halves]
        if any(q is None for q in ds):continue
        result.append(dict(bbox_px=[l,bottom-depth,r,bottom],descriptors=ds))
    return result

def match_texture(image,plot,legend):
    gray=np.asarray(image.convert("L"))
    models=[]
    for v in legend:
        d=swatch_model(gray,v["swatch_bbox_px"])
        if d is not None:models.append((v,d))
    if len(models)<2 or len(models)!=len(legend) or not all(v.get("band_complete") for v in legend):return []
    out=[]
    for p in bar_patches(gray,plot):
        scores=[]
        for d in p["descriptors"]:
            ranked=sorted([(distance(d,m),j) for j,(_,m) in enumerate(models)])
            scores.append(ranked)
        a,b=scores
        if a[0][1]!=b[0][1]:continue
        # Conservative review priority; preserve score and runner-up margin.
        if max(a[0][0],b[0][0])>.30 or min(a[1][0]-a[0][0],b[1][0]-b[0][0])<.10:continue
        idx=a[0][1];v=models[idx][0]
        out.append(dict(bbox_px=p["bbox_px"],legend_literal=v["text"],duration=v["duration"],
                        distances=[[[models[j][0]["text"],float(s)] for s,j in q] for q in scores],
                        legend_visual_evidence_ids=v.get("visual_evidence_ids",[]),
                        status="review_required",role="texture_patch_candidate_not_bar_value"))
    return out

def category_links(image,plot,legend,categories,subject,graph,measurement,ev,axis_ids):
    """Exact observed category + shared duration + local texture + recipe.

    A complete *category roster* is required. Missing OCR categories cannot
    silently shift the inferred midpoint boundaries. No bar count or order
    constraint is used; duplicated style/category proposals are withheld.
    """
    from panel_geometry import contains
    if measurement["status"]!="corroborated_candidate":return []
    if not legend or not all(v.get("band_complete") for v in legend):return []
    if subject.get("duration_role")!="curing_age_candidate" or subject.get("quantity_role")=="relative_candidate":return []
    if len(plot["frame_candidates"])!=1:return []
    local={m["code"]:m["evidence_id"] for m in subject.get("specimen_mentions",[]) if m["scope"]=="label_clause"}
    if len(local)<2:return []
    if len(categories)!=len(local) or {c["specimen_code"] for c in categories}!=set(local):return []
    frame=plot["frame_candidates"][0]["bbox_px"];x,y,z,t=frame
    cats=[]
    for c in categories:
        obs=ev.rows[c["visual_evidence_id"]]["observation"]
        poly=np.asarray(obs["source_polygon_px"])
        # Endpoint nearest the horizontal axis is the rotated tick anchor.
        edge=poly[[1,2]] if obs["rotation"]==-45 else poly[[0,3]]
        cx,cy=edge.mean(axis=0)
        if not x<=cx<=z or not t<=cy<=t+30:return []
        cats.append((float(cx),c))
    cats.sort(key=lambda q:q[0])
    gaps=np.diff([a for a,c in cats])
    if min(gaps)<12 or max(gaps)>1.30*min(gaps):return []
    known={d["normalized_hours"] for d in subject.get("durations",[]) if "normalized_hours" in d}
    if known and any(v["duration"]["hours"] not in known for v in legend):return []
    matches=match_texture(image,frame,legend)
    candidates=[]
    for v in matches:
        l,_,r,_=v["bbox_px"]
        eligible=[]
        for j,(cx,c) in enumerate(cats):
            left=(cats[j-1][0]+cx)/2 if j else max(x,cx-gaps[0]/2)
            right=(cats[j+1][0]+cx)/2 if j+1<len(cats) else min(z,cx+gaps[-1]/2)
            if l>=left+1 and r<=right-1:eligible.append(c)
        if len(eligible)!=1:continue
        c=eligible[0];sid=c["specimen_id"]
        rec=[e for e in graph["edges"] if e["source"]==sid and e["kind"]=="defined_in_table" and e["status"]=="explicit_candidate"]
        if len(rec)!=1:continue
        candidates.append((v,c,rec[0]))
    result=[]
    for v,c,rec in candidates:
        if sum(q["duration"]["hours"]==v["duration"]["hours"] and a["specimen_id"]==c["specimen_id"] for q,a,e in candidates)!=1:continue
        text_ids={local[c["specimen_code"]],*rec["evidence_ids"]}
        for e in graph["edges"]:
            if e["source"]==subject["subject_id"] and e["kind"] in ("measurement_candidate","condition_mentioned"):
                text_ids.update(e["evidence_ids"])
        mark=ev.add("shared_legend_texture_patch",v["bbox_px"],v)
        result.append(dict(specimen_code=c["specimen_code"],specimen_id=c["specimen_id"],recipe_edge_ids=[rec["id"]],
            condition_candidate=v["duration"],condition_role="curing_age_candidate",
            measurement=measurement["properties"],measurement_units=measurement["unit_candidates"],
            visual_evidence_ids=[mark,c["visual_evidence_id"],*axis_ids,*v["legend_visual_evidence_ids"]],
            shared_legend_evidence_ids=v["legend_visual_evidence_ids"],text_evidence_ids=sorted(text_ids),
            status="review_required",downstream_eligible=False,
            reason="shared_swatch_texture_and_explicit_category_candidate"))
    return result
