"""Regression tests for caption inventory and visible-region refinement."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skills/figure-rebuilt/scripts"))
from figure_inventory import inventory
from test_pdf_evidence import make_pdf


def fixture(path, drawing, raster=False):
    resources=b"/Font << /F1 4 0 R >>"
    if raster:
        resources+=b" /XObject << /Im1 6 0 R >>"
    objects=[
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 400 500]"
        b" /Resources << "+resources+b" >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length "+str(len(drawing)).encode()+b" >>\nstream\n"+drawing+b"endstream",
    ]
    if raster:
        pixels=bytes([0,0,0])*16
        objects.append(b"<< /Type /XObject /Subtype /Image /Width 4 /Height 4"
                       b" /ColorSpace /DeviceRGB /BitsPerComponent 8 /Length "
                       +str(len(pixels)).encode()+b" >>\nstream\n"+pixels+b"\nendstream")
    data=bytearray(b"%PDF-1.4\n"); offsets=[]
    for i,obj in enumerate(objects,1):
        offsets.append(len(data));data.extend(f"{i} 0 obj\n".encode()+obj+b"\nendobj\n")
    xref=len(data);size=len(objects)+1
    data.extend(f"xref\n0 {size}\n0000000000 65535 f \n".encode())
    for o in offsets:data.extend(f"{o:010} 00000 n \n".encode())
    data.extend(f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    path.write_bytes(data)


class InventoryTest(unittest.TestCase):
    def test_left_caption_wide_raster_and_body_reference(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"raster.pdf"
            fixture(p,b"q 340 100 0 1 0 0 cm Q\n"
                    b"q 340 0 0 100 30 250 cm /Im1 Do Q\n"
                    b"BT /F1 10 Tf 30 235 Td (Fig 1. Plot.) Tj ET\n"
                    b"BT /F1 10 Tf 30 223 Td (Second caption line.) Tj ET\n"
                    b"BT /F1 10 Tf 30 195 Td (Fig 2 shows a trend.) Tj ET\n",True)
            records=inventory(p)["figures"]
            self.assertEqual(len(records),1)
            f=records[0]
            self.assertIn("Second caption line",f["caption"])
            self.assertEqual(f["figure_id"],"1")
            q=f["geometry"]["proposals"][0]["bbox_pt"]
            for actual,expected in zip(q,(30,150,370,250)):
                self.assertAlmostEqual(actual,expected,delta=2)

    def test_visible_labels_and_invisible_geometry(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"vector.pdf"
            fixture(p,b"1 1 1 rg 40 230 320 210 re f\n"
                    b"0 0 0 RG 2 w 65 360 m 335 360 l 335 310 l S\n"
                    b"0 0 0 RG 2 w 65 280 m 335 280 l 335 240 l S\n"
                    b"0 0 0 rg BT /F1 10 Tf 130 370 Td (Chart title) Tj ET\n"
                    b"BT /F1 10 Tf 150 228 Td (Axis label) Tj ET\n"
                    b"BT /F1 10 Tf 30 206 Td (Figure 3. Two panels.) Tj ET\n")
            f=inventory(p)["figures"][0]
            q=f["geometry"]["proposals"][0]["bbox_pt"]
            self.assertGreater(q[1],105) # exclude white rectangle's upper extent
            self.assertLess(q[1],130) # retain title
            self.assertGreater(q[3],270) # retain bottom label
            self.assertLess(q[3],290) # exclude caption

    def test_existing_caption_fixture(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"chart.pdf";make_pdf(p)
            r=inventory(p)
            self.assertEqual([f["figure_id"] for f in r["figures"]],["1"])

    @unittest.skipUnless(os.environ.get("FIGURE_REBUILT_CORPUS"),"optional pinned real-paper corpus")
    def test_real_paper_annotations(self):
        sys.path.insert(0,str(ROOT/"benchmarks"))
        from evaluate_v02 import evaluate
        result=evaluate(Path(os.environ["FIGURE_REBUILT_CORPUS"]))
        self.assertTrue(result["passed"],result)


if __name__=="__main__":
    unittest.main()
