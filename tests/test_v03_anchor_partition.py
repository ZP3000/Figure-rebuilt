"""Adversarial geometry-only tests; no OCR or inferred reading order."""
import sys,unittest
from pathlib import Path
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skills/figure-rebuilt/scripts"))
from panel_anchor_partition import partition
from panel_geometry import box_iou,contains
from panel_engine import analyze

def grid(rows,cols):
    w,h=140,110
    im=Image.new("RGB",(cols*w,rows*h),"white");d=ImageDraw.Draw(im)
    labels=[]
    for i in range(rows*cols):
        x,y=(i%cols)*w,(i//cols)*h
        d.rectangle((x+12,y+26,x+w-12,y+h-12),fill="black")
        d.rectangle((x+12,y+8,x+22,y+17),fill="black")
        # Reversed label names deliberately: identity comes from coordinates.
        labels.append(dict(label=chr(97+rows*cols-1-i),bbox_px=[x+12,y+8,x+23,y+18]))
    return im,labels

class AnchorTest(unittest.TestCase):
    def assert_layout(self,im,labels,r):
        self.assertIsNotNone(r["selected"],r.get("reason"))
        layout=r["layouts"][r["selected"]]
        self.assertEqual(len(layout),len(labels))
        source={v["label"]:v["bbox_px"] for v in labels}
        for i,v in enumerate(layout):
            b=v["bbox_px"]
            self.assertTrue(contains(b,source[v["label"]]))
            self.assertTrue(contains(b,v["content_bbox_px"]))
            self.assertTrue(contains(v["partition_bbox_px"],b))
            self.assertTrue(contains([0,0,*im.size],b))
            self.assertTrue(all(box_iou(b,u["bbox_px"])==0 for u in layout[i+1:]))
        self.assertFalse(r["downstream_eligible"])
        self.assertEqual(r["status"],"review_required")
    def test_nine_panel(self):
        im,l=grid(3,3)
        self.assert_layout(im,l,partition(im,l))
    def test_twelve_panel(self):
        im,l=grid(3,4)
        self.assert_layout(im,l,partition(im,l))
    def test_irregular_row(self):
        im,l=grid(2,2);d=ImageDraw.Draw(im)
        # Last row contains only one central panel.
        d.rectangle((0,110,279,219),fill="white")
        d.rectangle((74,136,205,207),fill="black")
        d.rectangle((74,118,84,127),fill="black")
        l=l[:2]+[dict(label="x",bbox_px=[74,118,85,128])]
        self.assert_layout(im,l,partition(im,l))
    def test_one_coordinate_system_not_two_panels(self):
        im=Image.new("RGB",(300,220),"white");d=ImageDraw.Draw(im)
        d.rectangle((20,20,279,199),outline="black",width=2)
        d.line((20,70,150,90,279,52),fill="black",width=2)
        d.line((20,150,150,170,279,140),fill="black",width=2)
        labels=[dict(label="a",bbox_px=[240,75,252,90]),dict(label="b",bbox_px=[240,148,252,163])]
        r=partition(im,labels)
        self.assertIsNone(r["selected"])
    def test_duplicate_and_overlapping_anchors(self):
        im,l=grid(1,2)
        self.assertIsNone(partition(im,[l[0],l[0]])["selected"])
        self.assertIsNone(partition(im,[l[0],dict(label="x",bbox_px=l[0]["bbox_px"])])["selected"])
    def test_dense_image_cannot_be_split_by_label_count(self):
        im=Image.new("RGB",(200,100),"black")
        l=[dict(label="a",bbox_px=[15,10,25,20]),dict(label="b",bbox_px=[115,10,125,20])]
        self.assertIsNone(partition(im,l)["selected"])
    def test_opt_in_engine_review_only(self):
        im,l=grid(1,2)
        r=analyze(im,"Figure 1. (a) compressive; (b) flexural.",labels=l,use_ocr=False,geometry_strategy="anchor")
        self.assertEqual(r["status"],"review_required")
        self.assertFalse(r["downstream_eligible"])
        self.assertEqual(len(r["layouts"]),1)
        self.assertIn("experimental_anchor_geometry_requires_independent_validation",r["review_reasons"])

if __name__=="__main__":unittest.main()
