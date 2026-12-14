"""Region geometry independent of caption semantics and OCR.

Coordinates are source pixels, half-open. Masks are evidence transforms only;
no original image alteration. Dense cores and whitespace partitions are
proposals, not recognized scientific panels.
"""
from __future__ import annotations
import numpy as np
import cv2
from panel_split import bounds

def ink_mask(image,threshold=245):
    return np.asarray(image.convert("RGB")).min(axis=2)<threshold

def box_iou(a,b):
    inter=max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
    den=(a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-inter
    return inter/den if den else 0.

def contains(a,b,margin=0):
    return a[0]-margin<=b[0] and a[1]-margin<=b[1] and a[2]+margin>=b[2] and a[3]+margin>=b[3]

def dense_cores(mask):
    """Connected substantial dense blocks, robust to dark micrograph texture."""
    h,w=mask.shape
    _,_,stats,_=cv2.connectedComponentsWithStats(mask.astype("uint8"),8)
    out=[]
    for x,y,bw,bh,area in stats[1:]:
        if bw>=.08*w and bh>=.08*h and area>=.003*w*h and area/(bw*bh)>=.22:
            out.append([int(x),int(y),int(x+bw),int(y+bh)])
    return sorted(out,key=lambda b:(b[1],b[0]))

def structural_cores(mask):
    """Connected plot bodies, including low-fill axes, retaining nested regions."""
    h,w=mask.shape
    _,_,stats,_=cv2.connectedComponentsWithStats(mask.astype("uint8"),8)
    boxes=[]
    for x,y,bw,bh,area in stats[1:]:
        if bw>=.09*w and bh>=.09*h and area>=max(30,.0002*w*h):
            boxes.append([int(x),int(y),int(x+bw),int(y+bh)])
    boxes.sort(key=lambda q:(q[2]-q[0])*(q[3]-q[1]),reverse=True)
    result=[]
    for b in boxes:
        if any(contains(a,b) for a in result):continue
        result.append(b)
    return result[:80]

def _gaps(mask,axis):
    occ=mask.any(axis=0 if axis==0 else 1)
    gaps=[];start=None
    for i,v in enumerate(list(occ)+[True]):
        if not v and start is None:start=i
        elif v and start is not None:
            if start>0 and i<len(occ):gaps.append((start,i))
            start=None
    return gaps

def region_proposals(image):
    """Independent region evidence: component bodies and recursive gutters."""
    masks=[ink_mask(image,t) for t in (245,225)]
    h,w=masks[0].shape
    dense=[];cores=[];cells=[]
    for mask in masks:
        for source,target in ((dense_cores(mask),dense),(structural_cores(mask),cores)):
            for b in source:
                if not any(box_iou(b,v)>.85 for v in target):target.append(b)
    def visit(mask,b,depth):
        x,y,z,t=b
        if depth>4 or len(cells)>=80:return
        sub=mask[y:t,x:z]
        if sub.size==0:return
        q=bounds(sub)
        if not q:return
        bb=[x+q[0],y+q[1],x+q[2],y+q[3]]
        if (bb[2]-bb[0])>=.10*w and (bb[3]-bb[1])>=.10*h:
            if not any(box_iou(bb,a)>.9 for a in cells):cells.append(bb)
        for axis in (0,1):
            size=sub.shape[1-axis]
            candidates=[(a,c) for a,c in _gaps(sub,axis)
                        if a>=.12*size and size-c>=.12*size and c-a>=max(2,.009*size)]
            if not candidates:continue
            a,c=max(candidates,key=lambda v:v[1]-v[0])
            cut=b[axis]+(a+c)//2
            u=b.copy();v=b.copy();u[axis+2]=cut;v[axis]=cut
            visit(mask,u,depth+1);visit(mask,v,depth+1)
    visit(masks[1],[0,0,w,h],0)
    return dict(dense_cores=dense,structural_cores=cores,gutter_regions=cells)

def shared_band_hypotheses(mask,labels):
    """Detached horizontal bands outside all label rows, never declared legend."""
    if len(labels)<2:return []
    h,w=mask.shape
    centers=[(v["bbox_px"][0]+v["bbox_px"][2])/2 for v in labels]
    if max(centers)-min(centers)<.25*w:return []
    out=[]
    for edge in ("top","bottom"):
        if edge=="top":
            limit=min(v["bbox_px"][1] for v in labels)
            region=mask[:limit]
            shift=0
        else:
            limit=max(v["bbox_px"][3] for v in labels)
            region=mask[limit:]
            shift=limit
        if not region.size:continue
        # Band may be detached at either end; find last/first full-width gap.
        for a,b in _gaps(region,1):
            sub=region[:a] if edge=="top" else region[b:]
            bb=bounds(sub)
            if not bb:continue
            x0,y0,x1,y1=bb
            offset=shift+(0 if edge=="top" else b)
            if x1-x0<.78*w or y1-y0>.09*h:continue
            if b-a<max(2,.008*h):continue
            q=[x0,y0+offset,x1,y1+offset]
            out.append(dict(bbox_px=q,role="shared_band_candidate_unknown",
                            source="detached_horizontal_band",edge=edge,gap_px=b-a))
    out.sort(key=lambda q:q["gap_px"],reverse=True)
    return out[:4]

def hierarchy(image_size,layout,shared,frames,cores,relationships):
    """Explicit typed graph; containment and semantic relations stay distinct."""
    w,h=image_size
    nodes=[dict(id="figure",role="parent_figure",bbox_px=[0,0,w,h])]
    edges=[]
    for i,box in enumerate(frames):
        id=f"frame:{i}";nodes.append(dict(id=id,role="frame_strip_candidate",bbox_px=box))
        edges.append(dict(source="figure",target=id,kind="contains"))
    for i,s in enumerate(shared):
        id=f"shared:{i}";nodes.append(dict(id=id,**s));edges.append(dict(source="figure",target=id,kind="contains"))
    for i,core in enumerate(cores):
        cid=f"core:{i}"
        nodes.append(dict(id=cid,role="graphical_component",bbox_px=core))
        edges.append(dict(source="figure",target=cid,kind="contains_candidate"))
    for p in layout:
        id="panel:"+p["label"]
        nodes.append(dict(id=id,role="panel_candidate",bbox_px=p["bbox_px"]))
        edges.append(dict(source="figure",target=id,kind="contains"))
        for i,core in enumerate(cores):
            if contains(p["bbox_px"],core,margin=1):
                edges.append(dict(source=id,target=f"core:{i}",kind="contains_candidate"))
    # Vertically stacked cores with comparable horizontal footprints can
    # form a composite panel (e.g. micrograph + spectrum). Identity and
    # modality remain unresolved until text or panel evidence supports them.
    groups=[]
    for i,a in enumerate(cores):
        members=[i]
        for j,b in enumerate(cores):
            if i==j:continue
            overlap=max(0,min(a[2],b[2])-max(a[0],b[0]))
            if overlap<.8*min(a[2]-a[0],b[2]-b[0]):continue
            if min(a[3],b[3])-max(a[1],b[1])>2:continue
            members.append(j)
        key=tuple(sorted(set(members)))
        if len(key)>1 and key not in groups:groups.append(key)
    for j,key in enumerate(groups):
        boxes=[cores[i] for i in key]
        id=f"composite:{j}";nodes.append(dict(id=id,role="composite_region_hypothesis",
            bbox_px=[min(b[0] for b in boxes),min(b[1] for b in boxes),
                     max(b[2] for b in boxes),max(b[3] for b in boxes)]))
        edges.append(dict(source="figure",target=id,kind="contains_candidate"))
        for i in key:edges.append(dict(source=id,target=f"core:{i}",kind="contains_candidate"))
    for r in relationships:
        if r.get("parent"):
            edges.append(dict(source="panel:"+r["child"],target="panel:"+r["parent"],
                              kind=r["relation"],status=r["status"],point_marker=r["point_marker"]))
    return dict(nodes=nodes,edges=edges,status="review_required",downstream_eligible=False)


def _remove_isolated_noise(mask,max_area=2):
    """Remove only isolated 1–2 pixel components, not faint strokes or axes."""
    _,labels,stats,_=cv2.connectedComponentsWithStats(mask.astype("uint8"),8)
    small=np.flatnonzero((stats[:,4]<=max_area)&(np.arange(len(stats))!=0))
    removed=np.isin(labels,small) if len(small) else np.zeros_like(mask)
    return mask & ~removed,int(removed.sum())

def labelled_layouts(image,labels,geometry=None,search_budget=2000):
    """Return all plausible geometrical layouts for an explicit label set.

    Reuses the tested XY partition and core-margin adjudicator from V0.3.
    There is no caption parsing, OCR or expected data access in this module.
    """
    from panel_layout import _partition,_strip_frame,adjudicate_layouts
    im=image.convert("RGB");w,h=im.size
    mask=ink_mask(im)
    if len(labels)<2 or len({p["label"] for p in labels})!=len(labels):
        return dict(layouts=[],selected=None,search_truncated=False,reason="invalid_label_set",
                    shared_hypotheses=[],frame_strips=[])
    stripped,frames=_strip_frame(mask)
    frame_hypotheses=frames[:]
    # A dark tile perimeter is not a shared frame. Require a mostly
    # blank strip immediately inside all four sides before suppression.
    if frames:
        outer=bounds(mask);x,y,z,t=outer
        d=max(2,round(.018*min(z-x,t-y)))
        interior=[stripped[frames[0][3]:min(t,frames[0][3]+d),x:z],
                  stripped[max(y,frames[1][1]-d):frames[1][1],x:z],
                  stripped[y:t,frames[2][2]:min(z,frames[2][2]+d)],
                  stripped[y:t,max(x,frames[3][0]-d):frames[3][0]]]
        if all(a.size and a.mean()<=.35 for a in interior):mask=stripped
        else:frames=[]
    mask,removed=_remove_isolated_noise(mask)
    # All label pixels, even if the ink mask considers a glyph pale, must
    # remain inside its own candidate bounding box.
    for p in labels:
        a,b,c,d=p["bbox_px"]
        if not (0<=a<c<=w and 0<=b<d<=h):raise ValueError("label outside image")
    def search(m):
        budget={"remaining":search_budget,"truncated":False}
        raw=_partition(m,labels,[0,0,w,h],budget=budget)
        uniq={}
        total=max(1,int(m.sum()))
        for layout in raw:
            if any((p["bbox_px"][2]-p["bbox_px"][0])<.09*w or
                   (p["bbox_px"][3]-p["bbox_px"][1])<.09*h or
                   m[p["bbox_px"][1]:p["bbox_px"][3],p["bbox_px"][0]:p["bbox_px"][2]].sum()<.025*total
                   for p in layout):continue
            layout.sort(key=lambda p:p["label"])
            key=tuple((p["label"],tuple(p["bbox_px"])) for p in layout)
            uniq[key]=layout
        return list(uniq.values()),budget["truncated"]
    layouts,truncated=search(mask)
    selected=None;adjudication={}
    if not truncated:
        if len(layouts)==1:selected=0
        elif len(layouts)>1:selected,adjudication=adjudicate_layouts(layouts,mask)
    hypotheses=[]
    # Shared content is a separate region hypothesis; never promote it
    # automatically as a legend or discard it from source evidence.
    if selected is None or shared_band_hypotheses(mask,labels):
        for reg in shared_band_hypotheses(mask,labels):
            a,b,c,d=reg["bbox_px"]
            if any(not (p["bbox_px"][2]<=a or p["bbox_px"][0]>=c or
                        p["bbox_px"][3]<=b or p["bbox_px"][1]>=d) for p in labels):
                continue
            m=mask.copy();m[b:d,a:c]=False
            sub,trunc=search(m)
            if sub:
                hypotheses.append(dict(region=reg,layouts=sub,search_truncated=trunc,
                                       status="review_required"))
    return dict(layouts=layouts,selected=selected,search_truncated=truncated,
                adjudication=adjudication,shared_hypotheses=hypotheses,
                frame_strips=frames,frame_hypotheses=frame_hypotheses,
                isolated_noise_pixels_removed=removed,
                reason="unique_or_supported" if selected is not None else "geometry_unresolved")

