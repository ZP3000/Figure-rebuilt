import sys,unittest
from pathlib import Path
from PIL import Image,ImageDraw
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skills/figure-rebuilt/scripts"))
from panel_anchor_partition import partition,content_audit,prefer_edge_repair,partition_with_edge_repair
from panel_geometry import box_iou

def fixture(boxes,anchors=None,size=(300,240)):
    im=Image.new("RGB",size,"white");d=ImageDraw.Draw(im)
    labels=[]
    for i,b in enumerate(boxes):
        x,y,z,t=b;d.rectangle((x,y,z-1,t-1),fill=(60+i*10,60+i*10,60+i*10))
        a=anchors[i] if anchors else [x+3,y+3,x+12,y+13]
        d.rectangle((a[0],a[1],a[2]-1,a[3]-1),fill="black")
        labels.append(dict(label=chr(97+i),bbox_px=a))
    return im,labels

class AnchorTest(unittest.TestCase):
    def test_irregular_t_layout(self):
        boxes=[[5,5,295,110],[5,126,140,235],[155,126,295,235]]
        im,labels=fixture(boxes)
        # Reverse identities to ensure spatial order does not assign semantics.
        labels[0]["label"],labels[2]["label"]=labels[2]["label"],labels[0]["label"]
        r=partition(im,labels)
        self.assertIsNotNone(r["selected"])
        actual={p["label"]:p["bbox_px"] for p in r["layouts"][r["selected"]]}
        self.assertTrue(all(box_iou(actual[l["label"]],b)>.99 for l,b in zip(labels,boxes)))
        self.assertFalse(r["downstream_eligible"])
        self.assertEqual(r["content_audit"]["strong_ink_coverage"],1.)
    def test_nine_panel_and_bottom_labels(self):
        boxes=[];labels=[]
        for y in (5,85,165):
            for x in (5,105,205):
                boxes.append([x,y,x+90,y+57]);labels.append([x+40,y+61,x+50,y+70])
        im,ls=fixture(boxes,labels)
        r=partition(im,ls)
        self.assertIsNotNone(r["selected"])
        self.assertEqual(len(r["layouts"][r["selected"]]),9)
        self.assertEqual(r["content_audit"]["overlap_pixels"],0)
    def test_no_gutter_refuses_dense_image(self):
        im=Image.new("RGB",(200,100),"black")
        r=partition(im,[dict(label="a",bbox_px=[10,10,20,20]),dict(label="b",bbox_px=[150,10,160,20])])
        self.assertIsNone(r["selected"])
    def test_overlap_and_budget(self):
        im,ls=fixture([[5,5,140,235],[155,5,295,235]])
        r=partition(im,ls,max_states=1)
        self.assertIsNone(r["selected"])
        self.assertTrue(r["search_truncated"])
        ls[1]["bbox_px"]=ls[0]["bbox_px"]
        self.assertIsNone(partition(im,ls)["selected"])
    def test_content_ownership_detects_cut_stroke(self):
        mask=np.zeros((40,80),bool);mask[10:30,15:65]=True
        r=content_audit(mask,mask,[dict(bbox_px=[0,0,40,40]),dict(bbox_px=[40,0,80,40])])
        self.assertEqual(r["strong_ink_coverage"],1.)
        self.assertEqual(len(r["split_substantial_components"]),1)
    def test_content_audit_distinguishes_shared_and_missing(self):
        m=np.zeros((40,80),bool);m[5:15,5:25]=True;m[5:15,50:70]=True;m[30:34,5:70]=True
        l=[dict(bbox_px=[0,0,40,25]),dict(bbox_px=[40,0,80,25])]
        self.assertLess(content_audit(m,m,l)["strong_ink_coverage"],1.)
        self.assertEqual(content_audit(m,m,l,[[5,30,70,34]])["strong_ink_coverage"],1.)

    def test_edge_repair_must_remove_split_without_new_damage(self):
        def result(parts,non_noise=0,strong=0,overlap=0):
            return dict(selected=0,search_truncated=False,preferred_shared_hypothesis=None,
               content_audit=dict(split_substantial_components=[dict(bbox_px=b,area=30) for b in parts],
                   non_noise_ink_unassigned=non_noise,strong_ink_unassigned=strong,overlap_pixels=overlap))
        a=[1,2,10,20];b=[20,2,30,20];c=[40,2,50,20]
        base=result([a,b])
        self.assertTrue(prefer_edge_repair(base,result([a])))
        self.assertFalse(prefer_edge_repair(base,result([c])))
        self.assertFalse(prefer_edge_repair(base,result([a],non_noise=1)))
        self.assertFalse(prefer_edge_repair(base,result([a],strong=1)))
        self.assertFalse(prefer_edge_repair(base,result([a],overlap=1)))
        self.assertFalse(prefer_edge_repair(base,result([a,b])))
    def test_clean_layout_not_replaced(self):
        im,ls=fixture([[5,5,140,235],[155,5,295,235]])
        r=partition_with_edge_repair(im,ls)
        self.assertFalse(r["repair"]["attempted"])
        self.assertEqual(r["repair"]["chosen"],"baseline")
        self.assertFalse(r["downstream_eligible"])
    def test_audit_noise_is_not_silently_discarded(self):
        raw=np.zeros((40,80),bool);raw[8:30,5:25]=True;raw[0,79]=True
        strong=raw.copy();strong[0,79]=False
        r=content_audit(raw,strong,[dict(bbox_px=[0,0,40,40])])
        self.assertEqual(r["raw_ink_unassigned"],1)
        self.assertEqual(r["non_noise_ink_unassigned"],0)
        self.assertEqual(r["isolated_noise_ink_unassigned"],1)

    def test_fractional_anchor_rounding_preserves_source_evidence(self):
        im,ls=fixture([[5,5,140,235],[155,5,295,235]])
        ls[0]["bbox_px"]=[8.2,8.1,16.7,17.8]
        r=partition(im,ls)
        self.assertIsNotNone(r["selected"])
        q=next(p for p in r["layouts"][r["selected"]] if p["label"]=="a")["label_evidence"]
        self.assertEqual(q["bbox_px"],[8,8,17,18])
        self.assertEqual(q["original_label_bbox_px"],ls[0]["bbox_px"])
        self.assertEqual(ls[0]["bbox_px"],[8.2,8.1,16.7,17.8])
