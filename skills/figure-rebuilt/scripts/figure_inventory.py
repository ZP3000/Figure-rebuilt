"""Conservative local PDF figure inventory; no LLM or remote inference."""
from __future__ import annotations
import argparse
import json
import math
import re
from pathlib import Path
import numpy as np
import pdfplumber
from pdf_evidence import sha256_file

CAPTION = re.compile(r"^\s*(?:Fig(?:ure)?\.?)\s*(?P<id>[Ss]?\d+[a-z]?)\s*[:.]\s*(?P<text>.+)", re.I)
REFERENCE = re.compile(r"\b(?:Fig(?:ure)?\.?)\s*([Ss]?\d+[a-z]?)(?!\w)", re.I)


def box(obj):
    return tuple(float(obj[k]) for k in ("x0", "top", "x1", "bottom"))


def union(boxes):
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes))


def overlap(a, b):
    return max(0, min(a[2], b[2])-max(a[0], b[0]))


def candidates(page, lines=None):
    result = []
    lines = page.extract_text_lines() if lines is None else lines
    for i, line in enumerate(lines):
        match = CAPTION.match(line["text"])
        if not match:
            continue
        parts=[line]
        first=box(line)
        height=first[3]-first[1]
        for nxt in lines[i+1:]:
            prev=box(parts[-1]); b=box(nxt)
            gap=b[1]-prev[3]
            # Continuations share line spacing and left margin. Stop before
            # links, other captions, or a body-paragraph gap.
            if (gap < -1 or gap > max(3, height*.45)
                or abs(b[0]-first[0])>8 or b[3]-b[1]>height*1.4
                or CAPTION.match(nxt["text"])
                or re.match(r"\s*(?:https?://|doi\s*:|Table\s+\d)",nxt["text"],re.I)):
                break
            parts.append(nxt)
        result.append(dict(figure_id=match["id"].upper(),
                           caption="\n".join(p["text"] for p in parts),
                           bbox_pt=list(union([box(p) for p in parts])),
                           line_index=i,caption_line_indices=list(range(i,i+len(parts))),
                           status="caption_candidate"))
    return result


def ink_bands(page, bounds, dpi=144):
    """Measure visible marks, not invisible clipping/white PDF paths."""
    x0, y0, x1, y1 = bounds
    px0, py0, px1, py1 = page.bbox
    raster = np.asarray(page.to_image(resolution=dpi).original.convert("RGB"))
    sy, sx = raster.shape[0]/(py1-py0), raster.shape[1]/(px1-px0)
    l=max(0, math.floor((x0-px0)*sx)); r=min(raster.shape[1],math.ceil((x1-px0)*sx))
    t=max(0, math.floor((y0-py0)*sy)); b=min(raster.shape[0],math.ceil((y1-py0)*sy))
    # Low threshold retains pale colored scientific lines; ignore isolated noise.
    mask = raster[t:b,l:r].min(axis=2)<245
    ys = np.flatnonzero(mask.sum(axis=1)>=3)
    groups = []
    for y in ys:
        if groups and y-groups[-1][-1]<=9*sy:
            groups[-1].append(y)
        else:
            groups.append([y])
    result=[]
    for g in groups:
        if g[-1]-g[0]<2*sy:
            continue
        xs=np.flatnonzero(mask[g[0]:g[-1]+1].any(axis=0))
        if len(xs):
            result.append(tuple(map(float,(px0+(l+xs[0])/sx, py0+(t+g[0])/sy,
                           px0+(l+xs[-1]+1)/sx, py0+(t+g[-1]+1)/sy))))
    return result


def propose(page, caption, captions, max_gap=480):
    """Generate ranked proposals; pairing remains explicitly unverified."""
    x0, top, x1, _ = caption["bbox_pt"]
    px0, py0, px1, _ = page.bbox
    width=px1-px0
    cap=tuple(caption["bbox_pt"])
    center=(x0+x1)/2
    # Distinguish centered captions from column/left captions, but allow a
    # wide raster figure to extend beyond the short first caption line.
    full=(x1-x0>=width*.55 or abs(center-(px0+px1)/2)<width*.08)
    left,right=(px0,px1) if full else ((px0,(px0+px1)/2) if center<(px0+px1)/2 else ((px0+px1)/2,px1))
    floor=max(py0,top-max_gap)
    for other in captions:
        a,b,c,d=other["bbox_pt"]
        if d<top and min(c,right)>max(a,left):
            floor=max(floor,d)
    marks=[]
    for kind in ("image","curve","line","rect"):
        for index,obj in enumerate(page.objects.get(kind,[])):
            b=box(obj)
            if b[1]<floor or b[3]>top+1:
                continue
            col_ok=b[0]>=left-1 and b[2]<=right+1
            # A substantial image aligned to the caption may be full width.
            image_ok=(kind=="image" and overlap(b,cap)>0 and
                      (abs(b[0]-x0)<18 or full))
            wide_ok=(b[2]-b[0]>=width*.35 and overlap(b,cap)>0
                     and abs(b[0]-x0)<18)
            if not (col_ok or image_ok or wide_ok):
                continue
            if max(b[2]-b[0],b[3]-b[1])<2:
                continue
            marks.append((kind,index,b))
    if not marks:
        return dict(status="unresolved",reason="no_graphical_objects_in_search_window")
    groups=[]
    for mark in sorted(marks,key=lambda m:m[2][1]):
        if groups and mark[2][1]<=max(m[2][3] for m in groups[-1])+12:
            groups[-1].append(mark)
        else:
            groups.append([mark])
    seeds=[]
    for group in groups:
        b=union([m[2] for m in group])
        if b[2]-b[0]<8 or b[3]-b[1]<8:
            continue
        seeds.append((b,group))
    # An image that ends immediately above a caption is stronger evidence
    # than distant table rules or page headers.
    seeds.sort(key=lambda s: (max(0,top-s[0][3]), -len(s[1])))
    proposals=[]
    for seed, group in seeds:
        a,b,c,d=seed
        # Allow nearby vector labels/titles outside native object bounds.
        # Do not cross an earlier caption or the target caption.
        window=(max(px0,a-40),max(floor,b-18),min(px1,c+40),top)
        bands=ink_bands(page,window)
        supported=[q for q in bands if q[1]<d+1 and q[3]>b and overlap(q,seed)>0]
        # Include an adjoining title or axis label only when it is close.
        for q in bands:
            if q not in supported and any(
                overlap(q,s)>0 and max(q[1]-s[3],s[1]-q[3])<=12
                for s in supported):
                supported.append(q)
        refined=union(supported) if supported else seed
        proposals.append(dict(bbox_pt=list(refined), native_bbox_pt=list(seed),
                              gap_pt=top-refined[3],object_count=len(group),
                              object_types=sorted({m[0] for m in group}),
                              objects=[dict(type=m[0],index=m[1]) for m in group],
                              refinement="visible_ink" if supported else "native_fallback"))
    return dict(status="proposed_unverified" if proposals else "unresolved",
                proposals=proposals,
                warnings=["Above-caption figures only; pairing is a proposal.",
                          "Visible-ink bounds can omit extremely faint marks.",
                          "Column inference and nearest-band ranking are heuristic."])


def inventory(source):
    source=Path(source)
    records=[]; references=[]
    digest=sha256_file(source)
    with pdfplumber.open(source) as pdf:
        for n,page in enumerate(pdf.pages,1):
            caps=candidates(page)
            for cap in caps:
                records.append(dict(page=n,**cap,geometry=propose(page,cap,caps)))
            for i,line in enumerate(page.extract_text_lines()):
                for m in REFERENCE.finditer(line["text"]):
                    references.append(dict(page=n,line_index=i,figure_id=m[1].upper(),text=line["text"]))
        pages=len(pdf.pages)
    if sha256_file(source)!=digest:
        raise RuntimeError("source changed during inventory")
    return dict(schema_version="0.2",source_file=source.name,source_sha256=digest,
                pages=pages,figures=records,references=references,status="inventory_unverified")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("pdf",type=Path)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    result=inventory(a.pdf)
    with a.output.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2,ensure_ascii=False,allow_nan=False)


if __name__=="__main__":
    main()
