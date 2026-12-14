"""V0.3 prototype: two-panel whitespace split candidates, no label inference."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import numpy as np
from PIL import Image


def bounds(mask):
    ys,xs=np.where(mask)
    if not len(xs):
        return None
    return [int(xs.min()),int(ys.min()),int(xs.max()+1),int(ys.max()+1)]


def split_two(image, min_gap_fraction=.035, min_panel_fraction=.18):
    """Return ranked two-panel candidates in original image pixels, half-open.

    Caller must establish that two panels are expected. A whitespace cut alone
    cannot establish scientific panel identity; connected frames are unresolved.
    """
    if not 0<min_gap_fraction<.5 or not 0<min_panel_fraction<.5:
        raise ValueError("fractions must lie strictly between 0 and .5")
    im=image.convert("RGB")
    mask=np.asarray(im).min(axis=2)<245
    outer=bounds(mask)
    result=[]
    if outer:
        x0,y0,x1,y1=outer
        crop=mask[y0:y1,x0:x1]
        for axis,name in ((0,"left_right"),(1,"top_bottom")):
            occupancy=crop.any(axis=axis)
            size=len(occupancy)
            gaps=[]; start=None
            for i,occupied in enumerate(list(occupancy)+[True]):
                if not occupied and start is None:
                    start=i
                elif occupied and start is not None:
                    gaps.append((start,i));start=None
            for a,b in gaps:
                if b-a<max(4,min_gap_fraction*size):
                    continue
                if a<min_panel_fraction*size or size-b<min_panel_fraction*size:
                    continue
                first=crop.copy();second=crop.copy()
                if axis==0:
                    first[:,a:]=False;second[:,:b]=False
                else:
                    first[a:,:]=False;second[:b,:]=False
                first_box,second_box=bounds(first),bounds(second)
                if not first_box or not second_box:
                    continue
                if min(first.sum(),second.sum())<.06*crop.sum():
                    continue
                boxes=[[q[0]+x0,q[1]+y0,q[2]+x0,q[3]+y0]
                       for q in (first_box,second_box)]
                result.append(dict(orientation=name,boxes_px=boxes,
                                   gap_px=int(b-a),gap_fraction=float((b-a)/size)))
    result.sort(key=lambda q:q["gap_fraction"],reverse=True)
    return dict(schema_version="0.3-prototype",coordinate_space="image_top_origin_pixels_half_open",
                image_size_px=list(im.size),expected_count=2,outer_ink_bbox_px=outer,
                status="split_candidates_unverified" if result else "unresolved",
                candidates=result,
                warnings=["Expected count is supplied, not inferred.",
                          "Whitespace cuts may separate chart elements rather than panels.",
                          "Panel labels and caption associations are not inferred.",
                          "Shared borders and overlapping panels are unsupported."])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("image",type=Path)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--expected-count",type=int,choices=[2],required=True)
    a=p.parse_args()
    with Image.open(a.image) as im:
        result=split_two(im)
    with a.output.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2,allow_nan=False)


if __name__=="__main__":
    main()
