"""Regression and adversarial checks for the V0.3 repair cycle."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageDraw
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"skills/figure-rebuilt/scripts"),str(ROOT/"benchmarks")]
from panel_layout import caption_clauses, ocr_label_evidence, adjudicate_layouts
from panel_relationships import extract_relationships, corroborate_relationships, score_relationships
from evaluate_v03 import predict,score,read


class RepairTest(unittest.TestCase):
    def test_intro_sentence_and_conjunction(self):
        for caption in ("Figure 3. Common description. (a) strength, (b) relative change.",
                        "Figure 3. Common description: (a) strength and (b) relative change."):
            result=caption_clauses(caption)
            self.assertEqual(result["status"],"explicit_clause_candidates")
            self.assertEqual(result["clauses"]["a"]["text"],"strength")
            self.assertEqual(result["clauses"]["b"]["text"],"relative change.")
        for bad in ("Figure 3. Common description. (a) and (b) strength.",
                    "Figure 3. (a) strength or (b) change.",
                    "Figure 3. Strength (a), (b) change.",
                    "Figure 3. (a,b) strength and (c) flow."):
            self.assertEqual(caption_clauses(bad)["status"],"review_required",bad)

    @staticmethod
    def ocr_result(tokens):
        rows=[(t,90,x,y,w,h) for t,x,y,w,h in tokens]
        return {key:[r[i] for r in rows] for i,key in enumerate(
            ("text","conf","left","top","width","height"))}

    def test_explicit_labels_exclude_bare_noise(self):
        data=self.ocr_result([("(a)",20,20,15,10),("(b)",150,20,15,10),
                              ("B",100,100,10,10)])
        with patch("pytesseract.image_to_data",return_value=data):
            labels,evidence=ocr_label_evidence(Image.new("RGB",(240,160)),{"a","b"})
        self.assertEqual({o["label"] for o in labels},{"a","b"})
        self.assertEqual(len(labels),2)
        self.assertEqual(evidence["excluded"][0]["text"],"B")

    def test_multiscale_and_duplicate_parentheses(self):
        first=self.ocr_result([("(a)",10,10,15,12)])
        scaled=self.ocr_result([("(a)",30,30,45,36),("(b)",300,30,45,36)])
        with patch("pytesseract.image_to_data",side_effect=[first,scaled]):
            labels,evidence=ocr_label_evidence(Image.new("RGB",(200,100)),{"a","b"})
        self.assertEqual(len(labels),2)
        self.assertEqual(next(v for v in labels if v["label"]=="b")["bbox_px"],[100,10,115,22])
        self.assertEqual(len(next(v for v in labels if v["label"]=="a")["observations"]),2)
        dup=self.ocr_result([("(a)",10,10,15,12),("(a)",50,10,15,12),
                            ("(b)",100,10,15,12)])
        # Two spatially distinct explicit a labels must remain ambiguous.
        scaled_empty=self.ocr_result([])
        with patch("pytesseract.image_to_data",side_effect=[dup,scaled_empty]):
            labels,_=ocr_label_evidence(Image.new("RGB",(200,100)),{"a","b"})
        self.assertEqual([v["label"] for v in labels].count("a"),2)

    def test_graphical_core_adjudication_and_tie(self):
        im=Image.new("1",(300,180),0);d=ImageDraw.Draw(im)
        d.rectangle((35,25,125,145),fill=1);d.rectangle((175,25,265,145),fill=1)
        m=np.asarray(im,dtype=bool)
        def layout(a,b):return [dict(label="a",bbox_px=a),dict(label="b",bbox_px=b)]
        correct=layout([15,15,145,160],[155,15,285,160])
        asymmetric=layout([15,15,169,160],[171,15,285,160])
        selected,diag=adjudicate_layouts([asymmetric,correct],m)
        self.assertEqual(selected,1,diag)
        ambiguous=layout([15,15,144,160],[156,15,285,160])
        selected,_=adjudicate_layouts([correct,ambiguous],m)
        self.assertIsNone(selected)
        split_core=layout([15,15,110,160],[111,15,285,160])
        selected,_=adjudicate_layouts([split_core,correct],m)
        self.assertEqual(selected,1)

    def test_inset_reference_and_conflicts(self):
        cap=caption_clauses("Figure 9. Micrographs: (a) control; (b) blend; (c) magnification of point A; (d) magnification of point B.")
        context="Magnifying regions A and B in Figure 9a,b, the phases are visible."
        rel=extract_relationships(cap,context)
        self.assertEqual([(r["child"],r["parent"]) for r in rel],[("c","a"),("d","b")])
        self.assertTrue(all(r["status"]=="ordered_context_candidate_requires_review" for r in rel))
        visual=[dict(parent="a",point_marker="A",status="visual_candidate"),
                dict(parent="b",point_marker="B",status="visual_candidate")]
        matched=corroborate_relationships(rel,visual)
        self.assertTrue(all(r["status"]=="text_and_visual_candidate" for r in matched))
        score=score_relationships(matched,[["c","a","A"],["d","b","B"]])
        self.assertEqual(score["corroborated_correct"],2)
        self.assertTrue(score["passed_supported_gate"])
        self.assertFalse(score["downstream_eligible"])
        conflict=corroborate_relationships(rel,visual+[dict(parent="b",point_marker="A",status="visual_candidate")])
        self.assertIsNone(conflict[0]["parent"])
        self.assertEqual(conflict[0]["reason"],"visual_parent_conflict")
        no_body=corroborate_relationships(extract_relationships(cap),visual)
        self.assertTrue(all(r["parent"] is None for r in no_body))
        wrong_figure=extract_relationships(cap,"Regions A and B in Figure 8a,b.")
        self.assertTrue(all(r["parent"] is None for r in wrong_figure))
        contradicted=extract_relationships(cap,context+" Point A in Figure 9b.")
        self.assertIsNone(contradicted[0]["parent"])
        self.assertEqual(contradicted[0]["reason"],"conflicting_parent_references")
        swapped=corroborate_relationships(rel,[dict(parent="b",point_marker="A",status="visual_candidate"),
                                              dict(parent="a",point_marker="B",status="visual_candidate")])
        self.assertTrue(all(r["parent"] is None for r in swapped))
        self.assertFalse(score_relationships(swapped,[["c","a","point A"],["d","b","point B"]])["passed_supported_gate"])
        explicit=extract_relationships(cap,"Regions A and B in Figure 9a,b, respectively.")
        self.assertTrue(all(r["status"]=="explicit_text_candidate" for r in explicit))

    @unittest.skipUnless(os.environ.get("FIGURE_REBUILT_V03_CORPUS"),
                         "optional former blind corpus, now development regression")
    def test_repaired_development_corpus(self):
        corpus=Path(os.environ["FIGURE_REBUILT_V03_CORPUS"])
        with tempfile.TemporaryDirectory() as d:
            prediction=Path(d)/"pred.json"
            predict(corpus/"inputs.json",prediction)
            r=score(read(prediction),read(corpus/"gold.json"))
            self.assertEqual(r["incorrect_candidates"],0,r)
            self.assertEqual(r["correct_candidates"],5,r)
            self.assertFalse(r["relationship_gate_passed"]) # no body context supplied
            if (corpus/"inputs-repair-context.json").is_file():
                enriched=Path(d)/"pred-context.json"
                predict(corpus/"inputs-repair-context.json",enriched)
                context_result=score(read(enriched),read(corpus/"gold-repair-context.json"))
                self.assertTrue(context_result["relationship_gate_passed"],context_result)
                self.assertTrue(context_result["passed"],context_result)
