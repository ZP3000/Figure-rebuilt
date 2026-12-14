"""Coordinate and conflict invariants for scale-aware review-only label engine."""
import unittest,sys
from pathlib import Path
from unittest.mock import patch
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skills/figure-rebuilt/scripts"))
from panel_scale_labels import map_box,mapped,fuse,detect_scale_aware
from panel_engine import analyze

def hit(l,b,stage="native",kind="explicit",conf=90,source="global_ocr"):
    return dict(label=l,bbox_px=b,stage=stage,kind=kind,confidence=conf,source=source,text="("+l+")")

class ScaleEngineTest(unittest.TestCase):
    def test_anisotropic_mapping_and_provenance(self):
        self.assertEqual(map_box([10,20,30,40],(100,200),(300,400)),[30,40,90,80])
        h=hit("a",[10,20,30,40]);h["search_bbox_px"]=[0,0,50,60]
        o=mapped(h,(100,200),(300,400),"width_100")
        self.assertEqual(o["bbox_px"],[30,40,90,80])
        self.assertEqual(o["search_bbox_px"],[0,0,150,120])
        self.assertEqual(o["working_bbox_px"],h["bbox_px"])
        self.assertEqual(h["bbox_px"],[10,20,30,40])
    def test_out_of_bounds_and_invalid(self):
        self.assertEqual(map_box([-1,-1,101,201],(100,200),(300,400)),[0,0,300,400])
        for b in ([1,2,1,3],[float("nan"),1,2,3]):
            with self.assertRaises(ValueError):map_box(b,(100,200),(300,400))
    def test_bare_and_duplicate_conflicts(self):
        r=fuse({"a","b"},[hit("a",[1,1,10,10]),hit("a",[20,20,30,30]),hit("b",[40,40,50,50],kind="bare")])
        self.assertIsNone(r["labels"]["a"]["priority"])
        self.assertIsNone(r["labels"]["b"]["priority"])
    def test_cross_identity_conflict(self):
        r=fuse({"a","b"},[hit("a",[1,1,10,10]),hit("b",[1,1,10,10])])
        self.assertEqual(r["cross_identity_conflicts"],[["a","b"]])
        self.assertTrue(all(v["priority"] is None for v in r["labels"].values()))
    def test_duplicate_observations_not_counted_as_votes(self):
        a=hit("a",[0,0,10,10]);b=hit("a",[1,0,11,10]);c=hit("a",[2,0,12,10])
        f=lambda x:fuse({"a"},x)["labels"]["a"]["groups"][0]["representative"]["bbox_px"]
        self.assertEqual(f([a,b,c]),f([a]*20+[b,c]))
    def test_no_labels_no_fallback(self):
        im=Image.new("RGB",(100,100),"white")
        r=detect_scale_aware(im,set(),{},baseline={"candidates":[]})
        self.assertEqual(r["candidates"],[])
        self.assertTrue(r["review_only"])
    def test_engine_integration_preserves_review(self):
        im=Image.new("RGB",(300,180),"white");d=ImageDraw.Draw(im)
        d.rectangle((12,30,139,158),fill="black");d.rectangle((161,30,288,158),fill="black")
        labels=[hit("a",[15,12,25,23]),hit("b",[164,12,174,23])]
        for v in labels:
            x,y,z,t=v["bbox_px"];d.rectangle((x,y,z-1,t-1),fill="black")
        with patch("panel_engine.detect_labels",return_value={"candidates":labels}),patch("panel_scale_labels.detect_scale_aware",return_value={"candidates":labels,"review_only":True}):
            r=analyze(im,"Figure 1. (a) one; (b) two.",label_strategy="scale-aware")
        self.assertEqual(len(r["layouts"]),1)
        self.assertEqual(r["status"],"review_required")
        self.assertFalse(r["downstream_eligible"])
        self.assertEqual(r["expected_source"],"caption")
        with self.assertRaises(ValueError):analyze(im,"Figure 1. (a) one; (b) two.",labels=labels,label_strategy="scale-aware")
