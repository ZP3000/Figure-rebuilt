"""Tests for native legend projection, pattern evidence and conservative joins."""
import sys,unittest
from pathlib import Path
from PIL import Image,ImageDraw
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skills/figure-rebuilt/scripts"))
from legend_grid import native_lines,neutral_support
from shared_legend import fingerprint,band_entries
from bar_texture import descriptor,distance,match_texture,category_links
from v03_pipeline import resolve_legend,VisualEvidence

class LegendTests(unittest.TestCase):
    def test_native_word_projection_visible_only(self):
        im=Image.new("RGB",(200,100),"white")
        ImageDraw.Draw(im).rectangle((20,20,35,29),fill="black")
        native=dict(bbox_pt=[100,100,200,150],page_to_crop_scale=[2,2],image_size=[200,100],
            words=[dict(text="A1",x0=110,x1=118,top=110,bottom=115,upright=True),
                   dict(text="hidden",x0=135,x1=145,top=110,bottom=115,upright=True)])
        r=native_lines(native,[10,10,110,40],im)
        self.assertEqual(len(r),1);self.assertEqual(r[0]["text"],"A1")
        self.assertEqual(r[0]["bbox_px"],[20,20,36,30])
        self.assertEqual(r[0]["words"][0]["native_word_index"],0)
        self.assertEqual(native_lines(native,[0,0,10,10],im),[])
    def test_pdf_native_legend_and_ocr_end_to_end(self):
        import tempfile
        from pdf_semantic_pipeline import run_article,verify_pdf_figure
        from pdf_document import PDFDocument
        import json
        content=b"""BT /F1 11 Tf 45 760 Td (10.1234/vector-legend) Tj ET
0 0 0 RG 1 w 90 420 m 90 690 l 510 690 l 510 420 l 90 420 l S
1 0 0 RG 2 w 125 450 m 225 485 l 315 520 l 440 600 l S
0 0 1 RG 2 w 125 465 m 225 515 l 315 550 l 440 620 l S
1 0 0 RG 2 w 365 650 m 400 650 l S
0 0 1 RG 2 w 365 630 m 400 630 l S
0 0 0 rg BT /F1 12 Tf 405 646 Td (A1) Tj 0 -20 Td (A2) Tj ET
BT /F1 11 Tf 220 390 Td (Figure 1. Compressive strength.) Tj ET
"""
        objects=[b"<< /Type /Catalog /Pages 2 0 R >>",b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
                 b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
                 b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
                 b"<< /Length "+str(len(content)).encode()+b" >>\nstream\n"+content+b"\nendstream"]
        raw=b"%PDF-1.4\n";offsets=[]
        for j,o in enumerate(objects,1):
            offsets.append(len(raw));raw+=str(j).encode()+b" 0 obj\n"+o+b"\nendobj\n"
        off=len(raw);raw+=b"xref\n0 6\n0000000000 65535 f \n"
        for v in offsets:raw+=f"{v:010d} 00000 n \n".encode()
        raw+=b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n"+str(off).encode()+b"\n%%EOF\n"
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"source.pdf";p.write_bytes(raw);out=Path(d)/"out"
            audit=run_article(p,out,figures={"1"})
            self.assertTrue(audit["rows"][0]["valid"],audit["rows"])
            self.assertTrue(verify_pdf_figure(PDFDocument(p),out/"Fig1"))
            r=json.loads((out/"Fig1/report.json").read_text())
            self.assertEqual({w["text"] for w in r["native_pdf_evidence"]["words"]},{"A1","A2"})
            entries=[e for q in r["panels"] for e in q.get("plot",{}).get("legend_entries",[])]
            native={o["text"] for e in entries for o in e.get("local_text_observations",[]) if o.get("source")=="native_pdf_word_projection"}
            self.assertEqual(native,{"A1","A2"})
            self.assertFalse(r["downstream_eligible"])
    def test_neutral_unique_curve_not_grid(self):
        im=Image.new("RGB",(400,300),"white");d=ImageDraw.Draw(im)
        p=[40,30,360,260]
        d.line((60,180,320,80),fill="black",width=3)
        entry=dict(swatch=dict(style=dict(kind="neutral",gray=0,tolerance=18)),entry_bbox_px=[260,40,310,50])
        self.assertIsNotNone(neutral_support(im,p,entry,[entry],[]))
        self.assertIsNone(neutral_support(im,p,entry,[entry,dict(entry)],[]))
        im=Image.new("RGB",(400,300),"white");ImageDraw.Draw(im).line((60,160,320,160),fill="black",width=3)
        self.assertIsNone(neutral_support(im,p,entry,[entry],[]))
    def test_conflicting_legend_cannot_corroborate(self):
        graph=dict(nodes=[dict(id="s",kind="Specimen",code="A1")],
                   edges=[dict(id="r",kind="defined_in_table",source="s",status="explicit_candidate")])
        subject=dict(specimen_mentions=[],durations=[])
        r=resolve_legend(dict(text="A1",series_style_evidence=dict(pixel_count=80),
                             competing_grid_readings=[dict(text="A7")]),subject,graph)
        self.assertIn("competing_legend_readings",r["conflicts"])
        self.assertEqual(r["status"],"review_required")
    def test_texture_orientation_and_density(self):
        y,x=np.indices((24,24))
        slash=np.where((x+y)%6<2,0,255).astype("uint8")
        back=np.where((x-y)%6<2,0,255).astype("uint8")
        a=descriptor(slash);b=descriptor(back);c=descriptor(np.zeros((24,24),np.uint8))
        self.assertLess(distance(a,a),distance(a,b))
        self.assertLess(distance(a,b),distance(a,c))
    def test_same_hue_distinct_marker_shapes(self):
        from marker_style import marker_support
        im=Image.new("RGB",(400,300),"white");d=ImageDraw.Draw(im)
        d.rectangle((260,40,271,51),fill="red");d.polygon([(265,62),(259,73),(271,73)],fill="red")
        for x,y in [(70,200),(150,150),(220,110)]:d.rectangle((x,y,x+11,y+11),fill="red")
        for x,y in [(85,215),(165,165),(235,130)]:d.polygon([(x+6,y),(x,y+11),(x+12,y+11)],fill="red")
        sig=dict(kind="hue",hue=0,tolerance=7)
        entries=[dict(swatch=dict(style=sig,bbox_px=b),entry_bbox_px=[b[0],b[1],320,b[3]]) for b in ([260,40,272,52],[259,62,272,74])]
        results=[marker_support(im,[40,30,360,260],e,entries,[]) for e in entries]
        self.assertEqual([r["marker_signature"]["shape"] for r in results],["square","triangle"])
        self.assertEqual([len(r["components"]) for r in results],[3,3])
        self.assertIsNone(marker_support(im,[40,30,360,260],entries[0],[entries[0],dict(entries[0])],[]))
    def test_missing_shared_legend_does_not_force_match(self):
        im=Image.new("RGB",(300,200),"white")
        self.assertEqual(band_entries(im,[0,175,300,200]),[])
        self.assertEqual(match_texture(im,[10,10,290,170],[dict(text="7 d",swatch_bbox_px=[0,175,10,185],band_complete=False)]),[])
        self.assertEqual(category_links(im,dict(frame_candidates=[]),[],[],{},dict(edges=[]),
                                       dict(status="corroborated_candidate"),None,[]),[])
    def test_duplicate_or_missing_category_rejects(self):
        im=Image.new("RGB",(300,200),"white")
        subject=dict(duration_role="curing_age_candidate",specimen_mentions=[dict(code="A1",scope="label_clause",evidence_id="e1"),dict(code="A2",scope="label_clause",evidence_id="e2")])
        self.assertEqual(category_links(im,dict(frame_candidates=[dict(bbox_px=[10,10,290,170])]),
              [dict(band_complete=True)], [dict(specimen_code="A1")],subject,dict(edges=[]),
              dict(status="corroborated_candidate"),None,[]),[])

if __name__=="__main__":unittest.main()
