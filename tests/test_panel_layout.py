"""Label-anchored geometry and caption regression; no live OCR required."""
import sys
import unittest
from pathlib import Path
from PIL import Image, ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"skills/figure-rebuilt/scripts"))
from panel_layout import analyze, caption_clauses


def example(frame=False,legend=False,close=False):
    im=Image.new("RGB",(300,180),"white");d=ImageDraw.Draw(im)
    right=151 if close else 171
    if frame:d.rectangle((3,3,296,176),outline="black",width=2)
    d.rectangle((15,35,149,155),fill="black")
    d.rectangle((right,35,284,155),fill="black")
    labels=[]
    for label,x in (("a",18),("b",right+3)):
        d.rectangle((x,18,x+6,26),fill="black")
        labels.append(dict(label=label,bbox_px=[x,18,x+7,27],source="synthetic_fixture"))
    shared=[]
    if legend:
        d.rectangle((120,8,190,12),fill="black")
        shared=[dict(bbox_px=[120,8,191,13],source="synthetic_fixture",role="shared_legend")]
    return im,labels,shared


class LayoutTest(unittest.TestCase):
    def test_frame_close_and_shared_legend(self):
        for frame,legend,close in ((True,False,False),(False,True,False),
                                   (False,False,True),(True,True,True)):
            with self.subTest(frame=frame,legend=legend,close=close):
                im,labels,shared=example(frame,legend,close)
                # Reverse input order: identity is by label, not input position.
                r=analyze(im,"Figure 3. (b) 28 d flexural; (a) 28 d compressive.",
                          labels[::-1],shared)
                self.assertEqual(r["status"],"candidate_requires_independent_review")
                self.assertFalse(r["downstream_eligible"])
                self.assertEqual(len(r["layouts"]),1)
                a,b=r["layouts"][0]
                self.assertIn("compressive",a["caption_clause"]["text"])
                self.assertIn("flexural",b["caption_clause"]["text"])
                self.assertEqual(a["bbox_px"],[15,18,150,156])
                self.assertEqual(b["bbox_px"],[151 if close else 171,18,285,156])
                self.assertEqual(bool(r["frame_strips"]),frame)
                self.assertEqual(r["shared_regions"],shared)

    def test_unmarked_shared_legend_requires_review(self):
        im,labels,_=example(legend=True)
        r=analyze(im,"Figure 1. (a) A; (b) B.",labels)
        self.assertFalse(r["downstream_eligible"])
        self.assertEqual(r["status"],"review_required")
        hypotheses=r.get("shared_region_hypotheses",[])
        self.assertEqual(len(hypotheses),1)
        self.assertEqual(hypotheses[0]["region"]["role"],"shared_content_candidate_unknown")
        self.assertEqual(len(hypotheses[0]["layouts"]),1)

    def test_missing_duplicate_and_unexpected_labels(self):
        im,labels,_=example()
        for bad in (labels[:1],[labels[0],labels[0]],[]):
            r=analyze(im,"Figure 1. (a) A; (b) B.",bad)
            self.assertEqual(r["status"],"review_required")
            self.assertEqual(r["layouts"],[])
        self.assertFalse(analyze(im,"A common caption",labels)["downstream_eligible"])

    def test_touching_panels_abstain(self):
        im,labels,_=example(close=True)
        ImageDraw.Draw(im).line((149,80,151,80),fill="black")
        r=analyze(im,"Figure 1. (a) A; (b) B.",labels)
        self.assertEqual(r["status"],"review_required")

    def test_caption_ambiguity(self):
        for caption in ("Figure 2. (a), (b) strength",
                        "Figure 2. (a) and (b) strength",
                        "Figure 2. (a) strength; (a) flow",
                        "Figure 2. Strength (a) flow (b).",
                        "Figure 2. (a,b) strength; (c) flow."): 
            self.assertEqual(caption_clauses(caption)["status"],"review_required")

    def test_three_panel_mixed_grid(self):
        im=Image.new("RGB",(360,240),"white");d=ImageDraw.Draw(im)
        panels=[("a",(15,12,165,110)),("b",(183,12,344,110)),("c",(90,132,280,225))]
        labels=[]
        for label,(x0,y0,x1,y1) in panels:
            d.rectangle((x0,y0+16,x1,y1),fill="black")
            d.rectangle((x0+2,y0,x0+8,y0+8),fill="black")
            labels.append(dict(label=label,bbox_px=[x0+2,y0,x0+9,y0+9],
                               source="synthetic_fixture"))
        r=analyze(im,"Figure 3. (a) strength; (b) flow; (c) XRD.",labels)
        self.assertEqual(r["status"],"candidate_requires_independent_review")
        self.assertEqual([v["label"] for v in r["layouts"][0]],["a","b","c"])
        self.assertEqual([v["bbox_px"] for v in r["layouts"][0]],
                         [[x,y,z+1,w+1] for _,(x,y,z,w) in panels])

    def test_suffix_literal_three_panels(self):
        s="Figure 3. Strength versus material proportion (a), CaO dosage (b) and rotation speed (c)."
        r=caption_clauses(s)
        self.assertEqual(r["status"],"explicit_clause_candidates")
        self.assertEqual(r["clauses"]["b"]["text"],"CaO dosage")
        self.assertEqual(r["clauses"]["c"]["text"],"rotation speed")
        self.assertEqual(r["grammar"],"suffix_literal")
        for label,clause in r["clauses"].items():
            a,b=clause["marker_span"]
            self.assertEqual(s[a:b],"("+label+")")
            a,b=clause["clause_span"]
            self.assertEqual(s[a:b].strip(),clause["text"])

    def test_exact_caption_spans(self):
        s="Figure 1. Mechanical results: (a) strength; (b) flow."
        r=caption_clauses(s)
        self.assertEqual(r["status"],"explicit_clause_candidates")
        for label,clause in r["clauses"].items():
            a,b=clause["marker_span"]
            self.assertEqual(s[a:b],"("+label+")")
            a,b=clause["clause_span"]
            self.assertIn(clause["text"],s[a:b])
