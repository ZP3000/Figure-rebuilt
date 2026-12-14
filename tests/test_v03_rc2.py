"""Series/PDF adapter counterexamples; no annotated real-paper gold."""
import sys,tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skills/figure-rebuilt/scripts"))
from series_semantics import duration,explicit_id,build_series,category_memberships
from v03_pipeline import VisualEvidence,resolve_measurement
from semantic_schema import EvidenceGraph
from scientific_semantics import associate,verify_source
from specimen_variants import register_variants
from pdf_document import PDFDocument
from pdf_semantic_pipeline import run_article,verify_pdf_figure
from document_index import DocumentIndex

def minimal_pdf(path):
    """Handcrafted valid vector PDF, no additional library dependency."""
    content=b"""BT /F1 11 Tf 45 760 Td (10.1234/fixture) Tj ET
0 0 0 RG 1 w 90 420 m 90 690 l 510 690 l 510 420 l 90 420 l S
1 0 0 RG 3 w 130 460 m 220 530 l 340 570 l 460 620 l S
BT /F1 11 Tf 220 390 Td (Figure 1. Compressive strength.) Tj ET
BT /F1 11 Tf 45 300 Td (Table 1. Mix proportions.) Tj ET
0 0 0 RG 1 w 45 285 m 550 285 l S 45 260 m 550 260 l S 45 220 m 550 220 l S
45 285 m 45 220 l S 200 285 m 200 220 l S 375 285 m 375 220 l S 550 285 m 550 220 l S
BT /F1 10 Tf 95 270 Td (Sample) Tj 180 0 Td (GGBS) Tj 175 0 Td (FA) Tj ET
BT /F1 10 Tf 95 240 Td (A1) Tj 180 0 Td (80) Tj 175 0 Td (20) Tj ET
"""
    objects=[b"<< /Type /Catalog /Pages 2 0 R >>",
             b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
             b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
             b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
             b"<< /Length "+str(len(content)).encode()+b" >>\nstream\n"+content+b"\nendstream"]
    raw=b"%PDF-1.4\n";offsets=[0]
    for i,o in enumerate(objects,1):
        offsets.append(len(raw));raw+=str(i).encode()+b" 0 obj\n"+o+b"\nendobj\n"
    off=len(raw);raw+=b"xref\n0 6\n0000000000 65535 f \n"
    for v in offsets[1:]:raw+=f"{v:010d} 00000 n \n".encode()
    raw+=b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n"+str(off).encode()+b"\n%%EOF\n"
    path.write_bytes(raw)

def graph_fixture():
    g=EvidenceGraph("10.1234/test",b"literal source","fixture")
    evidence=g.source({"line":1},"A1 80 20")
    sid=g.node("Specimen","A1",code="A1",scope="document_local")
    rid=g.node("MixtureRow","row",cells=[])
    g.edge("defined_in_table",sid,rid,[evidence])
    sub=g.node("Figure","1",figure_id="1")
    return g,g.export(),sub,sid

def plot_fixture():
    im=Image.new("RGB",(400,320),"white")
    d=ImageDraw.Draw(im);d.line((55,220,330,80),fill="red",width=4)
    d.line((260,35,280,35),fill="red",width=3)
    e=dict(text="A1",entry_bbox_px=[258,30,312,42],
           swatch={"bbox_px":[260,33,281,38],"style":{"kind":"hue","hue":0,"tolerance":7}},
           series_style_evidence={"bbox_px":[55,80,331,223]},reason="distinct_hue_in_plot_interior")
    p=dict(frame_candidates=[{"bbox_px":[30,15,370,260]}],legend_entries=[e],interior_text=[],
           axes=[dict(axis="x",text="Curing time (days)")])
    return im,p,e

class SeriesTests(unittest.TestCase):
    def test_explicit_duration_and_composite(self):
        self.assertEqual(duration("28-days")["hours"],672)
        self.assertEqual(explicit_id("A1 (28 d)",{"A1":"x"})[0],"A1")
        self.assertEqual(explicit_id("A1 (28 d",{"A1":"x"}),(None,None))
        self.assertEqual(explicit_id("A10",{"A1":"x"}),(None,None))
    def test_complete_variable_age_chain(self):
        g,graph,sub,sid=graph_fixture();im,p,e=plot_fixture()
        ev=VisualEvidence(im,"a"*64,"1")
        vi=ev.add("legend",e["entry_bbox_px"],{"text":"A1"})
        ai=ev.add("axis",[40,275,180,290],{"text":"Curing time (days)"})
        subject=dict(subject_id=sub,text="Compressive strength",specimen_mentions=[],durations=[],quantity_role="absolute_candidate")
        m=dict(status="corroborated_candidate",properties=["compressive_strength"])
        l=dict(conflicts=[],visual_evidence_ids=[vi],data_origin="unspecified")
        r=build_series(im,p,[l],subject,graph,m,ev,"panel","Compressive strength",axis_ids=[ai])[0]
        self.assertTrue(r["complete_candidate"],r["conflicts"])
        self.assertEqual(r["specimen_id"],sid)
        self.assertEqual(r["condition_role"],"variable_curing_age")
        self.assertIsNone(r["condition_candidate"])
        self.assertIn(ai,r["visual_evidence_ids"])
        self.assertTrue(r["text_evidence_ids"])
        self.assertFalse(r["downstream_eligible"])
        self.assertTrue(ev.verify())
    def test_condition_ambiguity_not_complete(self):
        g,graph,sub,sid=graph_fixture();im,p,e=plot_fixture();p["axes"]=[dict(axis="x",text="Time (min)")]
        ev=VisualEvidence(im,"a"*64,"1")
        s=dict(subject_id=sub,text="Compressive strength",specimen_mentions=[],durations=[],quantity_role="absolute_candidate")
        r=build_series(im,p,[dict(conflicts=[],visual_evidence_ids=[],data_origin="unspecified")],s,graph,
                       dict(status="corroborated_candidate",properties=["compressive_strength"]),ev,"p","Compressive strength")[0]
        self.assertFalse(r["complete_candidate"])
        self.assertIn("variable_time_role_unresolved",r["conflicts"])
    def test_variant_does_not_merge_identity_or_extrapolate(self):
        g,_,_,base=graph_fixture()
        class I:
            figures={"1":{"locator":{"line":2},"caption":"LB-1.0-C represents the incorporation of 1.0% BaCl2 into A1 using the C mixing method."}}
        r={"A1":dict(node_id=base,ambiguous=False,rows=[])}
        register_variants(I(),g,r);self.assertIn("LB-1.0-C",r)
        self.assertNotIn("LB-2.0-C",r)
        self.assertNotEqual(r["LB-1.0-C"]["node_id"],base)
        edges=g.export()["edges"]
        self.assertFalse(any(e["source"]==r["LB-1.0-C"]["node_id"] and e["kind"]=="defined_in_table" for e in edges))
    def test_same_color_unresolved_does_not_become_complete(self):
        g,graph,sub,sid=graph_fixture();im,p,e=plot_fixture()
        e["series_style_evidence"]=None
        ev=VisualEvidence(im,"a"*64,"1")
        s=dict(subject_id=sub,text="Compressive strength",specimen_mentions=[],durations=[])
        r=build_series(im,p,[dict(conflicts=["unresolved_series_style"],visual_evidence_ids=[],data_origin="unspecified")],s,graph,
                        dict(status="corroborated_candidate",properties=["compressive_strength"]),ev,"p","Compressive strength")[0]
        self.assertFalse(r["complete_candidate"]);self.assertIn("no_separated_style_support",r["conflicts"])

class PDFTests(unittest.TestCase):
    def test_pdf_only_pipeline_and_reopen(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"test.pdf";minimal_pdf(p)
            i=PDFDocument(p);self.assertEqual(i.doi,"10.1234/fixture")
            self.assertIn("1",i.figures)
            r=associate(i,{"1"});self.assertTrue(verify_source(PDFDocument(p),r))
            out=Path(d)/"result";a=run_article(p,out,figures={"1"})
            self.assertTrue(a["rows"][0]["valid"],a["rows"])
            self.assertTrue(verify_pdf_figure(PDFDocument(p),out/"Fig1"))
            with self.assertRaises(ValueError):PDFDocument(p,"10.1234/wrong")
            (out/"Fig1"/"figure.png").write_bytes(b"changed")
            with self.assertRaises(ValueError):verify_pdf_figure(PDFDocument(p),out/"Fig1")
if __name__=="__main__":unittest.main()
