import sys
from pathlib import Path
import unittest
import shutil
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"skills/figure-rebuilt/scripts"))
from panel_character_boxes import confirmed_marker_box, split_character_boxes, refine


class CharacterBoxesTest(unittest.TestCase):
    def test_bottom_left_input_and_exact_marker(self):
        boxes=split_character_boxes("( 1 3 3 15 0\na 3 4 8 13 0\n) 8 3 10 15 0\n2 16 4 21 13 0\n8 21 4 25 13 0\nd 27 4 30 13 0",20)
        self.assertEqual(confirmed_marker_box("(a) 28 d",boxes,40),[1,5,10,17])
        self.assertIsNone(confirmed_marker_box("(b) 28 d",boxes,40))
        self.assertIsNone(confirmed_marker_box("(a) 7 d",boxes,40))
        self.assertIsNone(confirmed_marker_box("(a)",boxes,40))

    def test_overlap_is_not_a_tight_separable_marker(self):
        boxes=[(c,[i,0,i+2,5]) for i,c in enumerate("(a)28d")]
        self.assertIsNone(confirmed_marker_box("(a)28d",boxes,30))

    def test_reject_wrong_page_or_malformed_tesseract_records(self):
        self.assertFalse(split_character_boxes("A 1 2 3 4 1",20))
        self.assertFalse(split_character_boxes("A 1 2 3 NaN 0",20))

    @unittest.skipUnless(shutil.which("tesseract"),"requires local OCR")
    def test_ocr_attached_age_smoke(self):
        font=ImageFont.truetype("DejaVuSans.ttf",26)
        im=Image.new("L",(180,50),255)
        draw=ImageDraw.Draw(im)
        draw.text((14,6),"(a) 28 d",font=font,fill=0)
        tight=refine(im,[8,5,140,40],"(a) 28 d")
        self.assertIsNotNone(tight)
        self.assertLess(tight[2],65)
        self.assertGreater(tight[0],10)
