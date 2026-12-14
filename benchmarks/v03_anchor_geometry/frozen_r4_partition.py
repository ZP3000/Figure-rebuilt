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
from panel_geometry import ink_mask, box_iou, contains, _remove_isolated_noise, shared_band_hypotheses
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

def partition(image,labels,beam=8,max_states=1200,padding_fraction=.01):
    """Bounded local label partitions, with geometry-only review priority."""
    if not 0<=padding_fraction<=.05:raise ValueError("padding outside supported range")
    if not 1<=beam<=32 or max_states<1:raise ValueError("invalid search budget")
    im=image.convert("RGB");W,H=im.size
    base=dict(layouts=[],selected=None,search_truncated=False,shared_hypotheses=[],
              frame_strips=[],status="review_required",downstream_eligible=False)
    if not 2<=len(labels)<=26 or len({p["label"] for p in labels})!=len(labels):
        return dict(base,reason="invalid_label_set")
    for p in labels:
        x,y,z,t=p["bbox_px"]
        if not 0<=x<z<=W or not 0<=y<t<=H:raise ValueError("invalid label bounds")
    if any(_overlap(a["bbox_px"],b["bbox_px"]) for i,a in enumerate(labels) for b in labels[i+1:]):
        return dict(base,reason="overlapping_labels")
    labels=sorted(labels,key=lambda v:v["label"])
    raw=ink_mask(im,245);mask,noise=_remove_isolated_noise(raw)
    strong=ink_mask(im,210)
    # Conservative masks retain the raw image; excluded shared regions are
    # separate hypotheses, not silently removed from output.
    def search(m,sm):
        count=0;truncated=False
        @lru_cache(maxsize=None)
        def recurse(region,ids):
            nonlocal count,truncated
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
                return ((0.,[dict(label=labels[i]["label"],bbox_px=p,content_bbox_px=p[:],
                                     partition_bbox_px=list(region),label_evidence=labels[i])],[]),)
            splits=[]
            for axis in (0,1):
                other=1-axis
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
                    occ=np.minimum(proj[ks-1],proj[ks])/length
                    dense=np.minimum(sp[ks-1],sp[ks])/length
                    valid=ks[(dense<=.035)&(cross[ks]<=.040)]
                    if not len(valid):continue
                    # Each connected low-ink band supplies one candidate.
                    for run in _runs(valid.tolist()):
                        k=min(run,key=lambda k:(float(cross[k])+float(min(proj[k-1],proj[k])/length)*2,abs(k-(run[0]+run[-1])/2)))
                        gutter=len(run)/size
                        # Anchor interval only supplies a weak prior; do not
                        # assume all labels are upper-left or panels equal.
                        balance=abs(k/size-j/len(order))
                        cost=4*float(cross[k])+3*float(min(proj[k-1],proj[k])/length)+.025*balance-.9*gutter
                        splits.append((cost,axis,k+lo,tuple(sorted(left)),tuple(sorted(right)),
                                       dict(axis=axis,coordinate=k+lo,segment=list(region),
                                            gutter_px=len(run),strong_crossing=float(cross[k]),
                                            adjacent_ink_fraction=float(min(proj[k-1],proj[k])/length))))
            # Beam cuts per node; cap is algorithmic, reported as approximate
            # search rather than proof that the optimum is unique.
            splits.sort(key=lambda s:(s[0],s[1],s[2]))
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
            return tuple(list(unique.values())[:beam])
        rr=recurse((0,0,W,H),tuple(range(len(labels))))
        return list(rr),count,truncated
    results,count,truncated=search(mask,strong)
    shared=[]
    for reg in shared_band_hypotheses(mask,labels):
        b=reg["bbox_px"]
        if any(_overlap(b,p["bbox_px"]) for p in labels):continue
        x,y,z,t=b;m=mask.copy();s=strong.copy();m[y:t,x:z]=False;s[y:t,x:z]=False
        rr,n,tr=search(m,s)
        if rr:shared.append(dict(region=reg,layouts=[v[1] for v in rr],scores=[v[0] for v in rr],cuts=[v[2] for v in rr],search_truncated=tr))
        count+=n;truncated|=tr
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
    def padded(layout,shared_box=None):
        out=[]
        for v in layout:
            q=dict(v);a,b,c,d=q["content_bbox_px"];x,y,z,t=q["partition_bbox_px"]
            dx=max(1,math.ceil((c-a)*padding_fraction)) if padding_fraction else 0
            dy=max(1,math.ceil((d-b)*padding_fraction)) if padding_fraction else 0
            if shared_box is not None:
                if d<=shared_box[1]:t=min(t,shared_box[1])
                elif b>=shared_box[3]:y=max(y,shared_box[3])
            q["bbox_px"]=[max(x,a-dx),max(y,b-dy),min(z,c+dx),min(t,d+dy)]
            out.append(q)
        return out
    layouts=[padded(l,shared[preferred_shared]["region"]["bbox_px"] if i==0 and preferred_shared is not None else None)
             for i,l in enumerate(layouts)]
    for h in shared:
        h["layouts"]=[padded(l,h["region"]["bbox_px"]) for l in h["layouts"]]
    return dict(base,layouts=layouts,selected=selected,search_truncated=truncated,
                padding_fraction=padding_fraction,
                preferred_shared_hypothesis=preferred_shared,
                shared_hypotheses=shared,states=count,isolated_noise_pixels_removed=noise,
                cuts=[r[2] for r in results],scores=scores,
                reason="ranked_local_review_candidate" if selected is not None else "no_supported_partition")
