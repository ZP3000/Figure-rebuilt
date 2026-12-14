"""Unit and adversarial tests for independent V0.3 modules."""
import sys,unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"skills/figure-rebuilt/scripts"),str(ROOT/"benchmarks")]
from caption_compiler import compile_caption
from panel_labels import token_label
from panel_geometry import region_proposals,labelled_layouts,hierarchy
from panel_engine import analyze,solve_constraints
from evaluate_v03_modular import stage_row

def fixture():
    im=Image.new("RGB",(300,180),"white")
    d=ImageDraw.Draw(im)
    d.rectangle((12,30,139,158),fill="black")
    d.rectangle((161,30,288,158),fill="black")
    labels=[dict(label="a",bbox_px=[15,12,25,23],source="fixture"),
            dict(label="b",bbox_px=[164,12,174,23],source="fixture")]
    d.rectangle((15,12,24,22),fill="black");d.rectangle((164,12,173,22),fill="black")
    return im,labels

class ModularTest(unittest.TestCase):
    def test_caption_wrappers_and_prefix(self):
        cases=[
            ("Figure 1. Strength ((a) flexural; (b) compressive).",["flexural","compressive"]),
            ("Figure 1. Strength; (a) flexural; (b) compressive.",["flexural","compressive."]),
            ("Figure 1. Patterns at (a) 3 d, (b) 28 d.",["3 d","28 d."])]
        for s,expected in cases:
            r=compile_caption(s)
            self.assertEqual(r["status"],"explicit_clause_candidates",r)
            self.assertEqual([r["clauses"][k]["text"] for k in "ab"],expected)
            for k,v in r["clauses"].items():
                x,y=v["marker_span"];self.assertEqual(s[x:y],"("+k+")")
                x,y=v["clause_span"];self.assertEqual(s[x:y],v["text"])

    def test_respectively_scope(self):
        s="Figure 2. Images ((A), (B), and (C): C-S-H synthesized from CGA, CGB, and CGC, respectively; (D), (E), and (F): M-S-H synthesized from CGA, CGB, and CGC, respectively)."
        r=compile_caption(s)
        self.assertEqual(r["status"],"explicit_clause_candidates",r)
        self.assertEqual(r["clauses"]["b"]["text"],"CGB")
        self.assertIn("C-S-H",r["clauses"]["b"]["shared_scope"])
        self.assertIn("M-S-H",r["clauses"]["e"]["shared_scope"])
        self.assertEqual(len([v for v in r["ast"] if v["kind"]=="respectively_group"]),2)

    def test_caption_abstention_and_partial_scope(self):
        for s in ("Figure 2. (a) and (b) strength.",
                  "Figure 2. (a) strength; (a) flow.",
                  "Figure 2. (a), (b), and (c): material from A and B, respectively.",
                  "Figure 2. Common description.",
                  "Figure 2. Properties ((a) A; (b) B."):
            self.assertEqual(compile_caption(s)["status"],"review_required",s)
        r=compile_caption("Figure 3. SEM ((A,B): raw coal; (C): 300 °C).")
        self.assertEqual(r["status"],"review_required")
        self.assertEqual(r["expected_labels"],["a","b","c"])
        self.assertEqual(r["clauses"]["c"]["text"],"300 °C")
        self.assertNotIn("a",r["clauses"])
        self.assertTrue(any(v["kind"]=="shared_label_group" and "raw coal" in v["scope"] for v in r["ast"]))

    def test_label_token_styles(self):
        for s,name,kind in [("a.","a","explicit"),("B)","b","explicit"),
                            ("(C)","c","explicit"),("(d)28d","d","attached"),("A","a","bare")]:
            self.assertEqual(token_label(s)[:2],(name,kind))
        for s in ("CaO","A:","a.word","28d","MPa"):
            self.assertIsNone(token_label(s))

    def test_geometry_and_identity_independent(self):
        im,labels=fixture();g=region_proposals(im)
        self.assertGreaterEqual(len(g["structural_cores"]),2)
        r=labelled_layouts(im,labels)
        self.assertIsNotNone(r["selected"],r)
        a=analyze(im,"Figure 1. (b) flexural; (a) compressive.",labels=labels,use_ocr=False)
        self.assertEqual(a["status"],"candidate_requires_independent_review")
        self.assertFalse(a["downstream_eligible"])
        self.assertEqual(a["layouts"][0][0]["caption_clause"]["text"],"compressive.")
        self.assertEqual(a["expected_source"],"caller_hint")
        s=solve_constraints(im,{"a","b"},labels[:1],g)
        self.assertEqual(s["missing"],["b"])
        self.assertIsNone(s["selected"])
        other=dict(label="a",bbox_px=[35,36,45,47],source="competing_fixture")
        s=solve_constraints(im,{"a","b"},labels+[other],g)
        self.assertIsNone(s["selected"])

    def test_detached_band_is_explained_even_when_assignment_unresolved(self):
        im, labels = fixture()
        band = dict(bbox_px=[10, 1, 290, 5], role="shared_band_candidate_unknown")
        solution = dict(selected=None, missing=[], search_truncated=False, assignments=[
            dict(geometry=dict(shared_hypotheses=[dict(region=band)]))
        ])
        with patch("panel_engine.solve_constraints", return_value=solution):
            a = analyze(im, "Figure 1. (a) strength; (b) flow.", labels=labels, use_ocr=False)
        self.assertIn("shared_region_hypothesis_requires_review", a["review_reasons"])
        self.assertIn("no_unique_supported_assignment", a["review_reasons"])
        self.assertEqual(a["status"], "review_required")
        self.assertEqual(a["layouts"], [])
        self.assertEqual(a["shared_regions"], [])
        self.assertFalse(a["downstream_eligible"])
        nodes = a["region_hierarchy"]["nodes"]
        self.assertTrue(any(n["role"] == "shared_band_candidate_unknown" for n in nodes))

    def test_template_only_is_review(self):
        im,labels=fixture()
        labels[0]["source"]="coherent_local_glyph_templates"
        det=dict(candidates=labels,all_observations=[],status="candidate_pool")
        with patch("panel_engine.detect_labels",return_value=det):
            a=analyze(im,"Figure 1. (a) strength; (b) flow.")
        self.assertEqual(len(a["layouts"]),1)
        self.assertEqual(a["status"],"review_required")
        self.assertIn("template_only_label_requires_independent_corroboration",a["review_reasons"])
        self.assertFalse(a["downstream_eligible"])

    def test_single_local_read_is_review(self):
        im,labels=fixture()
        labels[0]["source"]="padded_gutter_corner"
        labels[0]["observations"]=[dict(source="padded_gutter_corner",scale=5)]
        det=dict(candidates=labels,all_observations=[],status="candidate_pool")
        with patch("panel_engine.detect_labels",return_value=det):
            a=analyze(im,"Figure 1. (a) strength; (b) flow.")
        self.assertEqual(len(a["layouts"]),1)
        self.assertEqual(a["status"],"review_required")
        self.assertEqual(a["weak_local_labels"],["a"])
        self.assertIn("single_local_read_requires_independent_corroboration",a["review_reasons"])

    def test_hierarchy_unresolved_composite(self):
        h=hierarchy((300,180),[],[],[],[[5,5,140,75],[5,80,140,165],[155,5,295,165]],[])
        ids={n["id"] for n in h["nodes"]}
        self.assertEqual(len(ids),len(h["nodes"]))
        self.assertTrue(any(n["role"]=="composite_region_hypothesis" for n in h["nodes"]))
        self.assertTrue(all(e["source"] in ids and e["target"] in ids for e in h["edges"]))
        self.assertFalse(h["downstream_eligible"])

    def test_module_scoring_distinguishes_identity_and_spatial(self):
        im,labels=fixture()
        a=analyze(im,"Figure 1. (a) strength; (b) flow.",labels=labels,use_ocr=False)
        gold=dict(answerable=True,panels=[dict(label="a",label_bbox_px=[80,80,90,90],
                 bbox_px=[12,12,140,159],caption_text="strength"),
                 dict(label="b",label_bbox_px=labels[1]["bbox_px"],
                 bbox_px=[161,12,289,159],caption_text="flow.")])
        r=stage_row(dict(id="fixture",result=a),gold)
        self.assertEqual(r["candidate_label_identity_recall"],1.)
        self.assertEqual(r["candidate_label_spatial_recall"],.5)
        self.assertTrue(r["caption_full_match"])
