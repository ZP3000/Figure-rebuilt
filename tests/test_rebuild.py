"""Smoke checks on synthetic drawings; run python -m unittest discover -s tests."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw
from pptx import Presentation


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills" / "figure-rebuilt" / "scripts" / "rebuild.py"


class ReconstructionSmokeTest(unittest.TestCase):
    def test_local_editable_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            image = folder / "source.png"
            source = Image.new("RGB", (240, 160), "white")
            draw = ImageDraw.Draw(source)
            draw.rectangle((30, 25, 115, 100), fill="#206090")
            draw.polygon([(150, 40), (220, 80), (150, 120)], fill="#b53d32")
            source.save(image)
            out = folder / "output"
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(image),
                 "--output-dir", str(out), "--ocr", "off", "--colors", "5",
                 "--min-area", "20"],
                capture_output=True, text=True, check=True)
            self.assertEqual(result.returncode, 0)
            manifest = json.loads((out / "manifest.json").read_text("utf-8"))
            self.assertGreater(manifest["native_shapes"], 0)
            self.assertEqual(manifest["status"], "experimental_unverified")
            self.assertTrue((out / "reconstructed.svg").exists())
            self.assertTrue((out / "preview.png").exists())
            ppt = Presentation(out / "reconstructed.pptx")
            self.assertEqual(len(ppt.slides), 1)
            self.assertGreater(len(ppt.slides[0].shapes), 0)
            self.assertEqual(Image.open(image).size, (240, 160))


if __name__ == "__main__":
    unittest.main()
