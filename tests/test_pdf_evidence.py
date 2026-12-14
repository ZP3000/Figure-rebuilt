"""Synthetic evidence tests independent of publisher content and network."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] /
                       "skills/figure-rebuilt/scripts"))
from pdf_evidence import extract_region, sha256_file
from digitize_points import Axis, calibrate


def make_pdf(path):
    drawing = (
        b"40 60 m 40 170 l 200 170 l S\n"
        b"1 0 0 RG 50 80 m 180 150 l S\n"
        b"BT /F1 10 Tf 45 40 Td (Figure 1. Synthetic chart.) Tj ET\n"
        b"BT /F1 10 Tf 45 190 Td (Figure 1 shows a trend.) Tj ET\n"
        b"BT /F1 10 Tf 45 205 Td (Figure 10 is unrelated.) Tj ET\n"
    )
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 240 240]"
        b" /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(drawing)).encode() + b" >>\nstream\n"
        + drawing + b"endstream",
    ]
    data = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data.extend(str(i).encode() + b" 0 obj\n" + obj + b"\nendobj\n")
    xref = len(data)
    data.extend(b"xref\n0 6\n0000000000 65535 f \n")
    for offset in offsets:
        data.extend(f"{offset:010} 00000 n \n".encode())
    data.extend(f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    path.write_bytes(data)


class EvidenceTest(unittest.TestCase):
    def test_vector_crop_and_reference_boundary(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "fixture.pdf"
            make_pdf(source)
            before = sha256_file(source)
            out = Path(tmp) / "result"
            manifest = extract_region(source, 1, (30, 60, 210, 185), out, "1", 144)
            self.assertEqual(manifest["source_sha256"], before)
            self.assertEqual(sha256_file(source), before)
            self.assertEqual(manifest["crop_size_px"], [360, 250])
            objects = json.loads((out / "native_objects.json").read_text())
            self.assertTrue(any(o["type"] in ("line", "curve") for o in objects))
            refs = json.loads((out / "references.json").read_text())
            self.assertEqual(len(refs), 2)
            self.assertEqual({r["kind"] for r in refs},
                             {"caption_candidate", "reference_candidate"})
            self.assertTrue((out / "figure.png").is_file())
            with self.assertRaises(FileExistsError):
                extract_region(source, 1, (30, 60, 210, 185), out, "1", 144)


class CalibrationTest(unittest.TestCase):
    def test_linear_reversed_y(self):
        self.assertAlmostEqual(Axis(200, 0, 100, 50).value(150), 25)
    def test_log_axis(self):
        self.assertAlmostEqual(Axis(0, 1, 100, 100, "log10").value(50), 10)
    def test_log_reversed_axis(self):
        self.assertAlmostEqual(Axis(100, 1, 0, 100, "log10").value(50), 10)
    def test_reject_invalid(self):
        for args in ((0, 0, 0, 1), (0, 0, 1, 10, "log10"),
                     (0, 0, 1, 1, "unknown")):
            with self.assertRaises(ValueError):
                Axis(*args)
        with self.assertRaises(ValueError):
            Axis(0, 0, 1, 1).value(2)
    def test_provenance(self):
        source = dict(coordinate_space="pixels", x_axis=dict(position0=0,
                      value0=0, position1=100, value1=10),
                      y_axis=dict(position0=100, value0=0, position1=0, value1=50),
                      series=[dict(id="M1", points=[[20, 40]])])
        result = calibrate(source)
        self.assertEqual(result["series"][0]["points"][0]["source_position"], [20,40])
        self.assertAlmostEqual(result["series"][0]["points"][0]["x"], 2)
        self.assertAlmostEqual(result["series"][0]["points"][0]["y"], 30)
        self.assertEqual(result["status"], "calibrated_unreviewed")


if __name__ == "__main__":
    unittest.main()
