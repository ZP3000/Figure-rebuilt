"""Synthetic counterexamples and end-to-end source contracts."""
import copy,io,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image,ImageDraw
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skills/figure-rebuilt/scripts"))
from plot_semantics import frame_candidates,style_signature,style_mask,ocr_lines,axis_observations,legend_candidates
from v03_pipeline import (VisualEvidence,bind_asset,run_figure,verify_report,validate_report,
                          resolve_measurement,resolve_legend)
from document_index import DocumentIndex
from semantic_schema import digest

def subject(prop="compressive_strength",role="unspecified"):
    return dict(properties=[prop],quantity_role=role,unit_candidates=[],conflicts=[],
                specimen_mentions=[],durations=[],duration_role="duration_role_unresolved",data_origin="unspecified")

def axis(prop="compressive_strength",unit="MPa",role="absolute_candidate"):
    return dict(axis="y",properties=[prop],units=[unit],quantity_role=role)

class PlotTests(unittest.TestCase):
    def test_frame_and_photo_rejection(self):
        im=Image.new("RGB",(400,300),"white")
        d=ImageDraw.Draw(im);d.line((70,30,70,240),fill="black",width=2);d.line((70,240,370,240),fill="black",width=2)
        self.assertEqual(len(frame_candidates(im,[0,0,400,300])),1)
        self.assertEqual(frame_candidates(Image.new("RGB",(400,300),"black"),[0,0,400,300]),[])
    def test_style_neutral_and_color(self):
        im=Image.new("RGB",(100,100),"white");d=ImageDraw.Draw(im)
        d.rectangle((5,5,30,12),fill="red");d.rectangle((40,5,65,12),fill="black")
        a=np.asarray(im);red=style_signature(a,[5,5,31,13]);black=style_signature(a,[40,5,66,13])
        self.assertEqual(red["kind"],"hue");self.assertEqual(black["kind"],"neutral")
        self.assertTrue(style_mask(a,red)[8,10]);self.assertFalse(style_mask(a,red)[8,45])
    def test_axis_agreement_not_a_fact(self):
        r=resolve_measurement(subject(),[axis()])
        self.assertEqual(r["status"],"corroborated_candidate")
        self.assertFalse(r["numeric_data_extracted"])
    def test_ratio_pressure_rejected(self):
        r=resolve_measurement(subject(role="relative_candidate"),[axis()])
        self.assertEqual(r["status"],"review_required")
        self.assertIn("relative_strength_pressure_conflict",r["conflicts"])
    def test_caption_axis_different_property(self):
        r=resolve_measurement(subject(),[axis("flexural_strength")])
        self.assertIn("axis_caption_property_conflict",r["conflicts"])
        self.assertEqual(r["status"],"review_required")
    def test_no_joint_axis_evidence(self):
        a=axis();a["units"]=[]
        b=axis();b["properties"]=[]
        self.assertEqual(resolve_measurement(subject(),[a,b])["status"],"review_required")
    def test_modality_not_quantity(self):
        self.assertEqual(resolve_measurement(subject("tg_dtg"),[axis("tg_dtg","percent","unspecified")])["status"],"review_required")
    def test_different_legend_recipe_scope(self):
        graph=dict(nodes=[dict(id="s",kind="Specimen",code="A1")],
                   edges=[dict(id="e",source="s",kind="defined_in_table",status="explicit_candidate")])
        s=subject();s["specimen_mentions"]=[dict(code="A2",scope="label_clause")]
        r=resolve_legend(dict(text="A1",series_style_evidence={"pixel_count":60}),s,graph)
        self.assertIn("legend_specimen_outside_explicit_caption_scope",r["conflicts"])
        self.assertEqual(r["status"],"review_required")
        self.assertIsNone(resolve_legend(dict(text="A10",series_style_evidence=None),s,graph)["specimen_id"])
    def test_no_style_no_series_assignment(self):
        s=subject()
        r=resolve_legend(dict(text="28 d",series_style_evidence=None),s,dict(nodes=[],edges=[]))
        self.assertEqual(r["status"],"review_required")
        self.assertEqual(r["duration_role"],"legend_duration_not_verified_curing_age")
    def test_visual_hash_mismatch(self):
        ev=VisualEvidence(Image.new("RGB",(100,100)), "a"*64,"1")
        k=ev.add("test",[0,0,10,10],{"text":"x"});self.assertTrue(ev.verify())
        ev.rows[k]["observation"]["text"]="y"
        with self.assertRaises(ValueError):ev.verify()

HTML='<html><head><meta name="citation_doi" content="10.1234/test"></head><body><article><figure id="f1"><h5>Figure 1.</h5><img src="figure.png"/><figcaption>Compressive strength (MPa).</figcaption></figure></article></body></html>'

class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.doc=self.root/"a.html";self.doc.write_text(HTML)
        self.path=self.root/"f.png";Image.new("RGB",(140,100),"white").save(self.path)
    def test_source_binding_and_multipart(self):
        i=DocumentIndex(self.doc)
        self.assertEqual(bind_asset(i,"1","figure.png")["literal_asset_reference"],"figure.png")
        with self.assertRaises(ValueError):bind_asset(i,"1","other.png")
        self.doc.write_text(HTML.replace("<img src=",'<img src="second.png"/><img src='))
        with self.assertRaises(ValueError):bind_asset(DocumentIndex(self.doc),"1","figure.png")
    def test_pipeline_and_persisted_verification(self):
        i=DocumentIndex(self.doc);sha=digest(self.path.read_bytes())
        r=run_figure(i,"1",self.path,"figure.png",sha)
        self.assertTrue(verify_report(i,self.path,r))
        self.assertEqual(r["panels"][0]["label"],"figure")
        self.assertFalse(r["strict_v03_accepted"])
        bad=copy.deepcopy(r);bad["visual_evidence"][0]["pixel_sha256"]="fake"
        with self.assertRaises(ValueError):validate_report(bad)
        Image.new("RGB",(140,100),"black").save(self.path)
        with self.assertRaises(ValueError):verify_report(i,self.path,r)
        with self.assertRaises(ValueError):run_figure(i,"1",self.path,"figure.png",sha)

if __name__=="__main__":unittest.main()
