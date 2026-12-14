import sys
import unittest
from pathlib import Path
from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"skills/figure-rebuilt/scripts"))
from caption_compiler import compile_caption
from panel_labels import token_label
from panel_geometry import region_proposals,hierarchy
from panel_engine import solve_constraints,analyze

class ModularTest(unittest.TestCase):
    def test_caption_scopes(self):
        for s in ("Figure 2. Results; (a) strength; (b) flow.",
                  "Figure 2. Results ((a) strength; (b) flow).",
                  "Figure 2. Results at (a) 3 d and (b) 7 d."):
            r=compile_caption(s)
            self.assertEqual(r["status"],"explicit_clause_candidates",s)
            self.assertEqual(set(r["clauses"]),{"a","b"})
        s="Figure 2. SEM ((A), (B), and (C): C-S-H synthesized from X, Y, and Z, respectively; (D), (E), and (F): M-S-H synthesized from X, Y, and Z, respectively)."
        r=compile_caption(s)
        self.assertEqual(r["status"],"explicit_clause_candidates")
        self.assertEqual(r["clauses"]["b"]["text"],"Y")
        self.assertIn("M-S-H",r["clauses"]["e"]["shared_scope"])
        for k,v in r["clauses"].items():
            a,b=v["clause_span"];self.assertEqual(s[a:b],v["text"])
            a,b=v["marker_span"];self.assertEqual(s[a:b].lower(),"("+k+")")
        self.assertEqual(compile_caption("Figure 2. (a,b) same condition.")["status"],"review_required")
        self.assertEqual(compile_caption("Figure 2. (a), (b) and (c): samples from X and Y, respectively.")["status"],"review_required")

    def test_label_tokens(self):
        for s in ("a.","a)","(a)","A","(a)3d"):
            self.assertEqual(token_label(s)[0],"a")
        for s in ("Al","Ca","a","AFt","28d"):
            self.assertIsNone(token_label(s))

    def test_geometry_and_constraint(self):
        im=Image.new("RGB",(300,180),"white");d=ImageDraw.Draw(im)
        d.rectangle((10,30,140,150),fill="black")
        d.rectangle((160,30,290,150),fill="black")
        labels=[dict(label="a",bbox_px=[15,15,25,25],explicit_parentheses=True),
                dict(label="b",bbox_px=[165,15,175,25],explicit_parentheses=True)]
        g=region_proposals(im)
        r=solve_constraints(im,{"a","b"},labels,g)
        self.assertIsNotNone(r["selected"])
        self.assertIsNone(solve_constraints(im,{"a","b"},labels[:1],g)["selected"])
        r=analyze(im,"Figure 1. (a) strength; (b) flow.",labels=labels,use_ocr=False)
        self.assertFalse(r["downstream_eligible"])
        self.assertTrue(any(n["id"]=="panel:a" for n in r["region_hierarchy"]["nodes"]))
        labels[0]["explicit_parentheses"]=False
        r=analyze(im,"Figure 1. (a) strength; (b) flow.",labels=labels,use_ocr=False)
        self.assertEqual(r["status"],"review_required")
