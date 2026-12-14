"""Label-anchored local cuts. Geometry only; no OCR, caption or gold dependency.

Partition at low-ink gutters between disjoint label groups. Use local cut
segments (not whole-image lines), beam-limited memoized recursion and
content preservation checks. Output proposals, never scientific acceptance.
"""
from __future__ import annotations
import math
from functools import lru_cache
import numpy as np
import cv2
from panel_geometry import ink_mask, box_iou, _remove_isolated_noise, shared_band_hypotheses
from panel_split import bounds

def _runs(values):
    result=[]
    for k in values:
        if result and k==result[-1][-1]+1:result[-1].append(k)
        else:result.append([k])
    return result

def _union(a,b):
    return [min(a[0],b[0]),min(a[1],b[1]),max(a[2],b[2]),max(a[3],b[3])]

def _overlap(a,b):
    return min(a[2],b[2])>max(a[0],b[0]) and min(a[3],b[3])>max(a[1],b[1])

def partition(image,labels,beam=8,max_states=1200,edge_aware=False):
    """Bounded local label partitions, with geometry-only review priority."""
    if beam<1 or max_states<1:raise ValueError("positive search budgets required")
    im=image.convert("RGB");W,H=im.size
    base=dict(layouts=[],selected=None,search_truncated=False,shared_hypotheses=[],
              frame_strips=[],status="review_required",downstream_eligible=False)
    if not 2<=len(labels)<=26 or len({p["label"] for p in labels})!=len(labels):
        return dict(base,reason="invalid_label_set")
    normalized=[]
    for p in labels:
        b=p["bbox_px"]
        if len(b)!=4 or any(isinstance(v,(bool,np.bool_)) or not isinstance(v,(int,float,np.integer,np.floating)) or not math.isfinite(v) for v in b):
            raise ValueError("invalid label coordinate")
        x,y,z,t=b
        if not 0<=x<z<=W or not 0<=y<t<=H:raise ValueError("invalid label bounds")
        q=[math.floor(x),math.floor(y),math.ceil(z),math.ceil(t)]
        # Outward rounding at raster slicing boundary; preserve projected
        # coordinates from OCR transforms as distinct evidence.
        item=dict(p,bbox_px=q)
        if list(b)!=q:item["original_label_bbox_px"]=list(b)
        normalized.append(item)
    labels=normalized
    if any(_overlap(a["bbox_px"],b["bbox_px"]) for i,a in enumerate(labels) for b in labels[i+1:]):
        return dict(base,reason="overlapping_labels")
    labels=sorted(labels,key=lambda v:v["label"])
    raw=ink_mask(im,245);mask,noise=_remove_isolated_noise(raw)
    strong=ink_mask(im,210)
    # Conservative masks retain the raw image; excluded shared regions are
    # separate hypotheses, not silently removed from output.
    def search(m,sm):
        count=0;truncated=False;pruned=False
        @lru_cache(maxsize=None)
        def recurse(region,ids):
            nonlocal count,truncated,pruned
            count+=1
            if count>max_states:truncated=True;return ()
            x,y,z,t=region;w=z-x;h=t-y
            if w<3 or h<3:return ()
            sub=m[y:t,x:z]; ss=sm[y:t,x:z]
            if len(ids)==1:
                i=ids[0];lb=labels[i]["bbox_px"];b=bounds(sub)
                if not b:return ()
                p=_union([x+b[0],y+b[1],x+b[2],y+b[3]],lb)
                if p[2]-p[0]<.06*W or p[3]-p[1]<.06*H or sub.sum()<max(12,.008*m.sum()):return ()
                return ((0.,[dict(label=labels[i]["label"],bbox_px=p,label_evidence=labels[i])],[]),)
            splits=[]
            for axis in (0,1):
                order=sorted(ids,key=lambda i:sum(labels[i]["bbox_px"][k] for k in (axis,axis+2)))
                # Count ink on either side of a cut. The half-open boundary
                # itself is between pixel columns, so inspect both neighbors.
                proj=sub.sum(axis=0 if axis==0 else 1)
                sp=ss.sum(axis=0 if axis==0 else 1)
                length=h if axis==0 else w;size=w if axis==0 else h;lo=region[axis]
                # Local connected-component continuity, not global number of bodies.
                _,_,stats,_=cv2.connectedComponentsWithStats(ss.astype("uint8"),8)
                cross=np.zeros(size+1,float)
                # Count adjacent strong-ink pixels, not merely the bounding
                # envelope of a connected component. A dense tile with a
                # detached bottom label can have an envelope over the seam.
                continuous=(ss[:,:-1]&ss[:,1:]).sum(axis=0) if axis==0 else (ss[:-1,:]&ss[1:,:]).sum(axis=1)
                cross[1:size]=continuous/length
                envelope=np.zeros(size+1,float)
                # An envelope is weaker than actual pixel continuity:
                # modulate its penalty by local occupancy on BOTH sides.
                for xx,yy,ww,hh,area in stats[1:]:
                    start,extent=(xx,ww) if axis==0 else (yy,hh)
                    span=hh if axis==0 else ww
                    if area<4 or extent<2:continue
                    pad=max(1,round(.025*extent))
                    if extent>2*pad:
                        envelope[start+pad:start+extent-pad]+=min(1.,span/max(1,length))*.15
                cross[1:size]+=envelope[1:size]*np.minimum(sp[:-1],sp[1:])/length
                for j in range(1,len(order)):
                    left,right=order[:j],order[j:]
                    a=max(math.ceil(labels[i]["bbox_px"][axis+2])-lo for i in left)
                    b=min(math.floor(labels[i]["bbox_px"][axis])-lo for i in right)
                    a=max(a,2);b=min(b,size-2)
                    if a>b:continue
                    # Candidate cut must not traverse a label. Wide clean
                    # gutters preferred; narrow/noisy gutters retained.
                    ks=np.arange(a,b+1)
                    dense=np.minimum(sp[ks-1],sp[ks])/length
                    valid=ks[(dense<=.035)&(cross[ks]<=.040)]
                    if not len(valid):continue
                    # Each connected low-ink band supplies one candidate.
                    for run in _runs(valid.tolist()):
                        def edge_support(k):
                            # A narrow seam can be just before a dense tile.
                            # Preserve the near-empty side in the neighboring
                            # panel, rather than clipping its detached label.
                            jump=abs(float(sp[k])-float(sp[k-1]))/length
                            return jump if edge_aware and len(run)<=max(4,round(.02*size)) and jump>=.20 else 0.
                        k=min(run,key=lambda k:(float(cross[k])+float(min(proj[k-1],proj[k])/length)*2-.08*edge_support(k),abs(k-(run[0]+run[-1])/2)))
                        gutter=len(run)/size
                        # Anchor interval only supplies a weak prior; do not
                        # assume all labels are upper-left or panels equal.
                        balance=abs(k/size-j/len(order))
                        cost=4*float(cross[k])+3*float(min(proj[k-1],proj[k])/length)+.025*balance-.9*gutter-.08*edge_support(k)
                        splits.append((cost,axis,k+lo,tuple(sorted(left)),tuple(sorted(right)),
                                       dict(axis=axis,coordinate=k+lo,segment=list(region),
                                            gutter_px=len(run),strong_crossing=float(cross[k]),density_edge_support=edge_support(k),
                                            adjacent_ink_fraction=float(min(proj[k-1],proj[k])/length))))
            # Beam cuts per node; cap is algorithmic, reported as approximate
            # search rather than proof that the optimum is unique.
            splits.sort(key=lambda s:(s[0],s[1],s[2]))
            if len(splits)>12:pruned=True
            results=[]
            for cost,axis,k,left,right,evidence in splits[:12]:
                l=list(region);r=list(region);l[axis+2]=k;r[axis]=k
                aa=recurse(tuple(l),left);bb=recurse(tuple(r),right)
                for ca,pa,ea in aa:
                    for cb,pb,eb in bb:
                        results.append((cost+ca+cb,pa+pb,[evidence]+ea+eb))
            # Equivalent cuts in blank gutters yield identical trimmed boxes.
            unique={}
            for item in sorted(results,key=lambda x:x[0]):
                key=tuple(sorted((v["label"],tuple(v["bbox_px"])) for v in item[1]))
                if key not in unique:unique[key]=item
            if len(unique)>beam:pruned=True
            return tuple(list(unique.values())[:beam])
        rr=recurse((0,0,W,H),tuple(range(len(labels))))
        return list(rr),count,truncated,pruned
    results,count,truncated,pruned=search(mask,strong)
    shared=[]
    for reg in shared_band_hypotheses(mask,labels):
        b=reg["bbox_px"]
        if any(_overlap(b,p["bbox_px"]) for p in labels):continue
        x,y,z,t=b;m=mask.copy();s=strong.copy();m[y:t,x:z]=False;s[y:t,x:z]=False
        rr,n,tr,sp=search(m,s)
        if rr:shared.append(dict(region=reg,layouts=[v[1] for v in rr],scores=[v[0] for v in rr],cuts=[v[2] for v in rr],search_truncated=tr))
        count+=n;truncated|=tr;pruned|=sp
    def rank(item):
        cost,layout,cuts=item
        # Similar label placement within adjacent similarly-sized panels is
        # supporting evidence, not an identity assignment or hard constraint.
        p=[]
        for q in layout:
            b=q["bbox_px"];a=q["label_evidence"]["bbox_px"]
            p.append([(a[0]+a[2]-2*b[0])/(2*(b[2]-b[0])),(a[1]+a[3]-2*b[1])/(2*(b[3]-b[1]))])
        p=np.asarray(p)
        return cost+.7*float(np.abs(p-np.median(p,axis=0)).mean())
    results.sort(key=rank)
    layouts=[sorted(r[1],key=lambda q:q["label"]) for r in results]
    scores=[float(rank(r)) for r in results]
    selected=0 if layouts and not truncated else None
    preferred_shared=None
    if selected is not None and shared:
        for i,h in enumerate(shared):
            b=h["region"]["bbox_px"]
            # The band must overlap horizontal extents of at least two
            # different panels on the same edge. No guessed scientific role.
            affected=[v for v in layouts[selected] if _overlap(v["bbox_px"],b)]
            if len(affected)<2:continue
            if not any(min(a["bbox_px"][2],c["bbox_px"][2])<=max(a["bbox_px"][0],c["bbox_px"][0])
                       for j,a in enumerate(affected) for c in affected[j+1:]):continue
            ranked=sorted(zip(h["scores"],h["layouts"],h["cuts"]),key=rank)
            h["scores"]=[float(rank(r)) for r in ranked]
            h["layouts"]=[sorted(r[1],key=lambda q:q["label"]) for r in ranked]
            h["cuts"]=[r[2] for r in ranked]
            if h["scores"][0]<=scores[selected]+.025:
                if preferred_shared is not None:
                    preferred_shared=None;break
                preferred_shared=i
    # A detached band does not prove a shared legend. Keep the alternate
    # normal layout; present shared hypothesis first only as review priority.
    if preferred_shared is not None:
        h=shared[preferred_shared]
        layouts=[h["layouts"][0]]+layouts
        scores=[h["scores"][0]]+scores
        results=[(h["scores"][0],h["layouts"][0],h["cuts"][0])]+results
        selected=0
    return dict(base,layouts=layouts,selected=selected,search_truncated=truncated,
                preferred_shared_hypothesis=preferred_shared,edge_aware=edge_aware,
                shared_hypotheses=shared,states=count,isolated_noise_pixels_removed=noise,
                cuts=[r[2] for r in results],scores=scores,beam_pruned=pruned,
                content_audit=content_audit(raw,strong,layouts[selected],
                    [shared[preferred_shared]["region"]["bbox_px"]] if preferred_shared is not None else [],denoised=mask) if selected is not None else None,
                reason="ranked_local_review_candidate" if selected is not None else "no_supported_partition")

def content_audit(raw,strong,layout,shared=(),denoised=None):
    """Measure coverage and split connected ink; never change source pixels.

    Full-image pixel ownership is explicitly audited. Small isolated marks
    are reported separately rather than equated with scientific content.
    """
    owner=np.zeros(raw.shape,dtype=np.int32)
    overlap=0
    for i,b in enumerate([p["bbox_px"] for p in layout]+list(shared),1):
        x,y,z,t=b
        sub=owner[y:t,x:z]
        overlap+=int((sub!=0).sum())
        sub[sub==0]=i
    missing=owner==0
    n=int(raw.sum());ns=int(strong.sum())
    if denoised is None:denoised,_=_remove_isolated_noise(raw)
    _,ids,stats,_=cv2.connectedComponentsWithStats(strong.astype("uint8"),8)
    splits=[];unassigned=[]
    for j,(x,y,w,h,area) in enumerate(stats[1:],1):
        if area<max(12,.00002*raw.size):continue
        a=owner[y:y+h,x:x+w][ids[y:y+h,x:x+w]==j]
        values,counts=np.unique(a,return_counts=True)
        real=[int(v) for v in values if v]
        if len(real)>1:
            splits.append(dict(bbox_px=[int(x),int(y),int(x+w),int(y+h)],area=int(area),
                               ownership={str(int(v)):int(c) for v,c in zip(values,counts)}))
        if np.any(values==0):
            unassigned.append(dict(bbox_px=[int(x),int(y),int(x+w),int(y+h)],area=int(area),
                                   unassigned_pixels=int(counts[values==0][0])))
    return dict(raw_ink_pixels=n,strong_ink_pixels=ns,
                raw_ink_unassigned=int((raw&missing).sum()),
                non_noise_ink_unassigned=int((denoised&missing).sum()),
                isolated_noise_ink_unassigned=int(((raw&~denoised)&missing).sum()),
                strong_ink_unassigned=int((strong&missing).sum()),
                raw_ink_coverage=1-int((raw&missing).sum())/max(1,n),
                strong_ink_coverage=1-int((strong&missing).sum())/max(1,ns),
                overlap_pixels=overlap,split_substantial_components=splits,
                partially_unassigned_substantial_components=unassigned,
                review_required=True)

def prefer_edge_repair(base,alternate):
    """Prefer a repair only if ownership evidence strictly improves.

    A split component can contain touching marks from different panels.
    Minority pixel counts are not semantic truth. Require a strict subset
    of split substantial source components and no loss/overlap increase.
    The alternative must never be upgraded to a verified crop.
    """
    if base.get("selected") is None or alternate.get("selected") is None:
        return False
    a=base.get("content_audit");b=alternate.get("content_audit")
    if not a or not b or alternate.get("search_truncated"):return False
    def keys(q):
        return {(tuple(x["bbox_px"]),x["area"]) for x in q["split_substantial_components"]}
    def shared_region(q):
        i=q.get("preferred_shared_hypothesis")
        return None if i is None else q["shared_hypotheses"][i]["region"]["bbox_px"]
    return (keys(b)<keys(a) and
            b["strong_ink_unassigned"]<=a["strong_ink_unassigned"] and
            b["non_noise_ink_unassigned"]<=a["non_noise_ink_unassigned"] and
            b["overlap_pixels"]<=a["overlap_pixels"] and
            shared_region(alternate)==shared_region(base))

def partition_with_edge_repair(image,labels,beam=8,max_states=1200):
    """Run anchor baseline, try narrow density edges only on split-ink risk."""
    base=partition(image,labels,beam,max_states)
    audit=base.get("content_audit") or {}
    if base["selected"] is None or not audit.get("split_substantial_components"):
        return dict(base,repair=dict(attempted=False,chosen="baseline",
                        reason="no_selected_layout_or_no_split_component"))
    alt=partition(image,labels,beam,max_states,edge_aware=True)
    chosen=prefer_edge_repair(base,alt)
    result=dict(alt if chosen else base)
    result["repair"]=dict(attempted=True,chosen="edge" if chosen else "baseline",
        reason="strict_subset_of_split_components_no_content_loss" if chosen else "no_clear_ownership_improvement",
        baseline=base,alternate=alt)
    return result

def main():
    import argparse,json,hashlib
    from pathlib import Path
    from PIL import Image
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("image",type=Path)
    p.add_argument("--labels",type=Path,required=True,help="JSON list of label and source-pixel bbox_px")
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--edge-repair",action="store_true")
    a=p.parse_args()
    labels=json.loads(a.labels.read_text(encoding="utf-8"))
    if not isinstance(labels,list):raise ValueError("labels must be a list")
    with Image.open(a.image) as im:
        r=partition_with_edge_repair(im,labels) if a.edge_repair else partition(im,labels)
    r.update(image_sha256=hashlib.sha256(a.image.read_bytes()).hexdigest(),
             labels_sha256=hashlib.sha256(a.labels.read_bytes()).hexdigest(),
             source="caller_supplied_anchors",coordinate_frame="source_pixels_top_left_half_open")
    with a.output.open("x",encoding="utf-8") as f:json.dump(r,f,indent=2,ensure_ascii=False,allow_nan=False)
if __name__=="__main__":main()
