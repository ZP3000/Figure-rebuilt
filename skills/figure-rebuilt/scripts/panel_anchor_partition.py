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

def _aligned_groups(ids,labels,axis,size):
    """Cluster anchor coordinates, never label names or reading order."""
    order=sorted(ids,key=lambda i:(labels[i]["bbox_px"][axis]+labels[i]["bbox_px"][axis+2])/2)
    centers={i:(labels[i]["bbox_px"][axis]+labels[i]["bbox_px"][axis+2])/2 for i in ids}
    extents=[labels[i]["bbox_px"][axis+2]-labels[i]["bbox_px"][axis] for i in ids]
    tol=max(.70*float(np.median(extents)),.012*size)
    groups=[]
    for i in order:
        if groups and centers[i]-min(centers[j] for j in groups[-1])<=tol:
            groups[-1].append(i)
        else:groups.append([i])
    return groups

def _line_barriers(mask,axis):
    """Protect thin, long straight strokes crossing a cut.

    This tests actual pixels, not a connected-component envelope. A long
    line through a plot cannot be treated as harmless merely because its
    fraction of the perpendicular projection is small.
    """
    a=mask if axis==1 else mask.T
    size,length=a.shape
    protected=np.zeros(size+1,dtype=bool)
    k=max(9,round(.20*size))
    if k>=size:return protected
    opened=cv2.morphologyEx(a.astype("uint8"),cv2.MORPH_OPEN,np.ones((k,1),np.uint8))
    _,_,stats,_=cv2.connectedComponentsWithStats(opened,8)
    for x,y,w,h,area in stats[1:]:
        if h<.30*size or w>max(4,.025*length) or h<8*w:continue
        # A plot stroke is thin relative to its surroundings. Do not
        # classify narrow columns of dense micrograph texture as axes.
        pad=max(4,round(.015*length))
        surrounding=a[y:y+h,max(0,x-pad):min(length,x+w+pad)]
        if surrounding.size and float(surrounding.mean())>.40:continue
        margin=max(3,round(.07*size))
        if h>2*margin:
            protected[y+margin:y+h-margin+1]=True
    return protected

def _anchor_shape_penalty(layout,image_size):
    """A nearby aligned anchor provides a size scale, not an equal-grid rule."""
    W,H=image_size
    pos=[];boxes=[]
    for p in layout:
        b=p["content_bbox_px"];q=p["label_evidence"]["bbox_px"]
        pos.append([(q[0]+q[2])/2,(q[1]+q[3])/2])
        boxes.append(b)
    penalty=0.
    for axis,size in enumerate((W,H)):
        other=1-axis;other_size=(H,W)[axis]
        for i,c in enumerate(pos):
            # Only nearest aligned anchors, in both directions.
            for sign in (-1,1):
                neighbors=[j for j,d in enumerate(pos) if i!=j and sign*(d[axis]-c[axis])>0
                           and abs(d[other]-c[other])<=.075*other_size]
                if not neighbors:continue
                j=min(neighbors,key=lambda k:abs(pos[k][axis]-c[axis]))
                gap=abs(pos[j][axis]-c[axis])
                if gap<.08*size:continue
                extent=boxes[i][axis+2]-boxes[i][axis]
                penalty+=max(0.,.45-extent/gap)
    return penalty/max(1,len(layout))

def _trim_detached_boundary_fragments(mask,region,label):
    """Separate tiny detached boundary remnants from a one-anchor cell.

    No source pixels are deleted. The remnant must sit near a cell edge,
    be narrow in the perpendicular direction, and be separated by a large
    blank band. Record it separately rather than asserting its owner.
    """
    x,y,z,t=region
    sub=mask[y:t,x:z]
    cell=list(region);orphans=[]
    # At most two trims, each requires a large empty separation and a
    # negligible fraction of the cell ink. Preserve the supplied anchor.
    for axis in (0,1):
        a,b,c,d=cell
        v=mask[b:d,a:c]
        size=v.shape[1-axis];perp=v.shape[axis]
        if size<20 or perp<20:continue
        p=v.sum(axis=0 if axis==0 else 1)
        total=int(p.sum())
        if not total:continue
        for run in sorted(_runs(np.flatnonzero(p==0).tolist()),key=len,reverse=True):
            if len(run)<max(8,.08*size):break
            lo=cell[axis];k=lo+run[len(run)//2]
            # Only the side containing the entire anchor can be retained.
            if label[axis+2]<=k:keep_low=True
            elif label[axis]>=k:keep_low=False
            else:continue
            local=k-lo
            rem=v[:,local:] if axis==0 and keep_low else v[:,:local] if axis==0 else v[local:,:] if keep_low else v[:local,:]
            n=int(rem.sum())
            if not n or n>max(4,.006*total):continue
            rb=bounds(rem)
            if not rb:continue
            shift=[a,b]
            if keep_low:shift[axis]+=local
            q=[rb[0]+shift[0],rb[1]+shift[1],rb[2]+shift[0],rb[3]+shift[1]]
            other=1-axis
            width=q[other+2]-q[other]
            edge=min(q[other]-cell[other],cell[other+2]-q[other+2])
            if width>max(5,.07*perp) or edge>.06*perp:continue
            orphans.append(dict(bbox_px=q,ink_pixels=n,role="detached_boundary_fragment_owner_unresolved"))
            if keep_low:cell[axis+2]=k
            else:cell[axis]=k
            break
    return cell,orphans

def _body_extent_alert(mask,layout):
    """Flag a large extension unsupported by substantial graphic bodies.

    This is only an ambiguity guard, not a requirement of one core per
    panel. A legitimate outlying legend can trigger review.
    """
    alerts=[]
    for p in layout:
        x,y,z,t=p["content_bbox_px"]
        sub=mask[y:t,x:z];h,w=sub.shape
        _,_,stats,_=cv2.connectedComponentsWithStats(sub.astype("uint8"),8)
        cores=[(a,b,a+c,b+d) for a,b,c,d,n in stats[1:]
               if c>=.16*w and d>=.16*h and n>=.001*w*h]
        if not cores:continue
        a=min(q[0] for q in cores);b=min(q[1] for q in cores)
        c=max(q[2] for q in cores);d=max(q[3] for q in cores)
        extension=max(a/w,(w-c)/w,b/h,(h-d)/h)
        if extension>.35:
            alerts.append(dict(label=p["label"],unexplained_margin_fraction=float(extension),
                               reason="large_extent_beyond_graphic_body"))
    return alerts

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
        total_ink=int(m.sum())
        # Direct, bounded anchor-grid proposals are evaluated before the
        # alternative beam. They do not require a full combinatorial search.
        grid_count=0
        @lru_cache(maxsize=None)
        def direct(region,ids,policy):
            nonlocal grid_count
            grid_count+=1
            if grid_count>200:return ()
            if len(ids)==1:return recurse(region,ids)
            x,y,z,t=region
            options=[]
            for axis in (0,1):
                size=region[axis+2]-region[axis]
                groups=_aligned_groups(ids,labels,axis,size)
                if len(groups)<2:continue
                centers=[float(np.median([(labels[i]["bbox_px"][axis]+labels[i]["bbox_px"][axis+2])/2 for i in g])) for g in groups]
                spacing=np.diff(centers)
                nominal=size/len(groups)
                # Only use the grid shortcut when anchor spacing supports it.
                if min(spacing)<.55*nominal or max(spacing)>1.50*nominal:continue
                cuts=[];bad=False;localcost=0.
                for j in range(1,len(groups)):
                    left=tuple(sorted(i for g in groups[:j] for i in g))
                    right=tuple(sorted(i for g in groups[j:] for i in g))
                    candidates=local_options(region,left,right,axis,expected=size*j/len(groups))
                    if not candidates:bad=True;break
                    # Prefer a safe seam near the anchor lattice. When
                    # none is local, fall back to the general search.
                    nearby=[v for v in candidates if abs(v[1]-(region[axis]+size*j/len(groups)))<=max(3,.06*nominal)]
                    nominal_cut=region[axis]+size*j/len(groups)
                    if policy=="nearest":
                        cost,k,ev=min(nearby or candidates,key=lambda v:(abs(v[1]-nominal_cut),v[0],v[1]))
                    else:
                        cost,k,ev=min(nearby or candidates,key=lambda v:(v[0],v[1]))
                    cuts.append((k,ev));localcost+=cost
                if bad or any(a[0]>=b[0] for a,b in zip(cuts,cuts[1:])):continue
                edges=[region[axis]]+[k for k,_ in cuts]+[region[axis+2]]
                layouts=[(localcost,[],[e for _,e in cuts])]
                for j,group in enumerate(groups):
                    r=list(region);r[axis]=edges[j];r[axis+2]=edges[j+1]
                    children=direct(tuple(r),tuple(sorted(group)),policy)
                    if not children:layouts=[];break
                    layouts=sorted([(a+c,b+d,e+f) for a,b,e in layouts for c,d,f in children],key=lambda v:v[0])[:beam]
                options+=layouts
            return tuple(sorted(options,key=lambda v:v[0])[:beam])

        @lru_cache(maxsize=None)
        def profiles(region,axis):
            x,y,z,t=region;sub=m[y:t,x:z];ss=sm[y:t,x:z]
            proj=sub.sum(axis=0 if axis==0 else 1)
            sp=ss.sum(axis=0 if axis==0 else 1)
            size=len(proj);length=sub.shape[axis]
            _,_,stats,_=cv2.connectedComponentsWithStats(ss.astype("uint8"),8)
            cross=np.zeros(size+1,float)
            continuous=(ss[:,:-1]&ss[:,1:]).sum(axis=0) if axis==0 else (ss[:-1,:]&ss[1:,:]).sum(axis=1)
            cross[1:size]=continuous/length
            envelope=np.zeros(size+1,float)
            for xx,yy,ww,hh,area in stats[1:]:
                start,extent=(xx,ww) if axis==0 else (yy,hh)
                span=hh if axis==0 else ww
                if area<4 or extent<2:continue
                pad=max(1,round(.025*extent))
                if extent>2*pad:envelope[start+pad:start+extent-pad]+=min(1.,span/max(1,length))*.15
            cross[1:size]+=envelope[1:size]*np.minimum(sp[:-1],sp[1:])/length
            return proj,sp,cross,_line_barriers(ss,axis),length

        def local_options(region,left,right,axis,expected=None):
            proj,sp,cross,barrier,length=profiles(region,axis)
            size=len(proj);lo=region[axis]
            a=max(2,max(math.ceil(labels[i]["bbox_px"][axis+2])-lo for i in left))
            b=min(size-2,min(math.floor(labels[i]["bbox_px"][axis])-lo for i in right))
            if a>b:return []
            ks=np.arange(a,b+1)
            dense=np.minimum(sp[ks-1],sp[ks])/length
            valid=ks[(dense<=.035)&(cross[ks]<=.040)&(~barrier[ks])]
            out=[]
            for run in _runs(valid.tolist()):
                def pixel_cost(k):
                    ink=float(min(proj[k-1],proj[k])/length)
                    near=(.65*abs(k-expected)/size) if expected is not None else 0.
                    return 4*float(cross[k])+3*ink+near
                ks=[min(run,key=lambda k:(pixel_cost(k),abs(k-(run[0]+run[-1])/2)))]
                if expected is not None:
                    near=min(run,key=lambda k:abs(k-expected))
                    if near not in ks:ks.append(near)
                for k in ks:
                    cost=pixel_cost(k)+.025*abs(k/size-len(left)/(len(left)+len(right)))-.9*len(run)/size
                    ev=dict(axis=axis,coordinate=k+lo,segment=list(region),gutter_px=len(run),
                            strong_crossing=float(cross[k]),adjacent_ink_fraction=float(min(proj[k-1],proj[k])/length),
                            predicted_grid_coordinate=expected+lo if expected is not None else None)
                    out.append((cost,k+lo,ev))
            return out


        @lru_cache(maxsize=None)
        def recurse(region,ids):
            nonlocal count,truncated
            count+=1
            if count>max_states:truncated=True;return ()
            x,y,z,t=region;w=z-x;h=t-y
            if w<3 or h<3:return ()
            sub=m[y:t,x:z]; ss=sm[y:t,x:z]
            if len(ids)==1:
                i=ids[0];lb=labels[i]["bbox_px"]
                cell,orphans=_trim_detached_boundary_fragments(m,region,lb)
                a,b,c,d=cell;inside=m[b:d,a:c];bb=bounds(inside)
                if not bb:return ()
                p=_union([a+bb[0],b+bb[1],a+bb[2],b+bb[3]],lb)
                if p[2]-p[0]<.06*W or p[3]-p[1]<.06*H or inside.sum()<max(12,.008*total_ink):return ()
                # An unresolved fragment adds a cost; never treat it as
                # verified neighboring content.
                penalty=.5*sum(v["ink_pixels"] for v in orphans)/max(1,int(inside.sum()))
                return ((penalty,[dict(label=labels[i]["label"],bbox_px=p,content_bbox_px=p[:],
                                     partition_bbox_px=cell,label_evidence=labels[i],unassigned_fragments=orphans)],[]),)
            splits=[]
            for axis in (0,1):
                other=1-axis
                order=sorted(ids,key=lambda i:sum(labels[i]["bbox_px"][k] for k in (axis,axis+2)))
                for j in range(1,len(order)):
                    left=tuple(sorted(order[:j]));right=tuple(sorted(order[j:]))
                    for cost,k,evidence in local_options(region,left,right,axis):
                        splits.append((cost,axis,k,left,right,evidence))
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
        root=(0,0,W,H);ids=tuple(range(len(labels)))
        grids=list(direct(root,ids,"cost"))+list(direct(root,ids,"nearest"))
        rr=list(recurse(root,ids))
        # Preserve a proven direct proposal when the alternative search
        # exhausts budget. It remains review-only, never certified unique.
        if grids:
            rr=grids+rr
        unique={}
        for v in rr:
            key=tuple(sorted((q["label"],tuple(q["bbox_px"])) for q in v[1]))
            if key not in unique or v[0]<unique[key][0]:unique[key]=v
        return list(unique.values()),count+grid_count,truncated, bool(grids)
    results,count,truncated,direct_found=search(mask,strong)
    shared=[]
    for reg in shared_band_hypotheses(mask,labels):
        b=reg["bbox_px"]
        if any(_overlap(b,p["bbox_px"]) for p in labels):continue
        x,y,z,t=b;m=mask.copy();s=strong.copy();m[y:t,x:z]=False;s[y:t,x:z]=False
        rr,n,tr,direct_shared=search(m,s)
        if rr:shared.append(dict(region=reg,layouts=[v[1] for v in rr],scores=[v[0] for v in rr],cuts=[v[2] for v in rr],search_truncated=tr,direct_found=direct_shared))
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
        return cost+.7*float(np.abs(p-np.median(p,axis=0)).mean())+2.0*_anchor_shape_penalty(layout,(W,H))
    results.sort(key=rank)
    layouts=[sorted(r[1],key=lambda q:q["label"]) for r in results]
    scores=[float(rank(r)) for r in results]
    selected=0 if layouts and (not truncated or direct_found) else None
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
    alerts=_body_extent_alert(strong,layouts[selected]) if selected is not None else []
    # Do not promote a plausible but substantially unsupported envelope.
    # Alternative layouts remain in the evidence record for manual review.
    if alerts:selected=None
    return dict(base,layouts=layouts,selected=selected,search_truncated=truncated,
                ambiguity_alerts=alerts,
                padding_fraction=padding_fraction,direct_grid_found=direct_found,
                approximate_search=True,
                preferred_shared_hypothesis=preferred_shared,
                shared_hypotheses=shared,states=count,isolated_noise_pixels_removed=noise,
                cuts=[r[2] for r in results],scores=scores,
                reason="ranked_local_review_candidate" if selected is not None else
                       "ambiguous_graphic_extent" if alerts else "no_supported_partition")
