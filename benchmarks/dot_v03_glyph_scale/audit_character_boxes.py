"""Measure optional OCR character boxes without changing detector decisions."""
from pathlib import Path
import argparse
import hashlib
import json
import sys

from PIL import Image
import cv2
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"skills/figure-rebuilt/scripts"))
from panel_character_boxes import refine
from panel_geometry import box_iou


def run(base, output):
    root=base/"v03-source-comparison"
    align={row["id"]:row for row in json.loads((root/"alignment.json").read_text())}
    pred=json.loads((base/"v03-dot-glyph-scale/predictions.json").read_text())
    observations=[]
    for fig in pred:
        a=align[fig["id"]]
        assert a["alignment_verified"]
        png=root/(fig["name"]+"-pdf.png")
        assert hashlib.sha256(png.read_bytes()).hexdigest()==a["pdf_crop_sha256"]
        transform=np.diag([a["pdf_size"][0]/a["jpeg_size"][0],a["pdf_size"][1]/a["jpeg_size"][1]])@np.array(a["warp"])
        back=cv2.invertAffineTransform(transform)
        def project(box):
            x,y,r,t=box
            pts=np.array([[x,y,1],[r,y,1],[x,t,1],[r,t,1]])@back.T
            return [float(pts[:,0].min()),float(pts[:,1].min()),float(pts[:,0].max()),float(pts[:,1].max())]
        with Image.open(png) as im:
            for v in fig["detection"]["all_observations"]:
                if v.get("kind")!="attached": continue
                box=refine(im,v["word_bbox_px"],v["text"])
                observations.append(dict(figure=fig["id"],label=v["label"],
                    old=project(v["bbox_px"]), refined=project(box) if box is not None else None))
    # Inputs and predictions are never adjusted using this diagnostic gold.
    audit={(v["id"],v["label"]):v["tight_visible_ink_bbox"] for v in json.loads((root/"audit_scored.json").read_text())}
    paired=[(box_iou(o["old"],audit[o["figure"],o["label"]]),
             box_iou(o["refined"],audit[o["figure"],o["label"]]))
            for o in observations if o["refined"] is not None and (o["figure"],o["label"]) in audit]
    result=dict(observations=len(observations),refined=sum(o["refined"] is not None for o in observations),
                distinct_figure_label_pairs=len({(o["figure"],o["label"]) for o in observations}),
                distinct_refined_pairs=len({(o["figure"],o["label"]) for o in observations if o["refined"] is not None}),
                paired_instances_with_targeted_audit=len(paired),
                paired_old_iou=[round(a,4) for a,_ in paired],paired_new_iou=[round(b,4) for _,b in paired],
                changes_detector_outputs=False)
    print(json.dumps(result,indent=2))
    output.write_text(json.dumps(result,indent=2)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    run(args.base,args.output)
