"""Synthetic regression for conservative two-panel cuts."""
import sys
import unittest
from pathlib import Path
from PIL import Image, ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"skills/figure-rebuilt/scripts"))
from panel_split import split_two


class PanelTest(unittest.TestCase):
    def test_horizontal_and_vertical(self):
        for vertical in (False,True):
            im=Image.new("RGB",(240,240),"white");d=ImageDraw.Draw(im)
            rectangles=[(10,30,100,210),(140,30,230,210)]
            if vertical:
                rectangles=[(y0,x0,y1,x1) for x0,y0,x1,y1 in rectangles]
            for box in rectangles:d.rectangle(box,fill="black")
            r=split_two(im)
            self.assertEqual(r["status"],"split_candidates_unverified")
            q=r["candidates"][0]
            self.assertEqual(q["orientation"],"top_bottom" if vertical else "left_right")
            self.assertEqual(q["boxes_px"],[[x,y,z+1,w+1] for x,y,z,w in rectangles])

    def test_shared_frame_and_blank_abstain(self):
        im=Image.new("RGB",(240,240),"white");d=ImageDraw.Draw(im)
        d.rectangle((5,5,234,234),outline="black",width=2)
        d.rectangle((10,30,100,210),fill="black")
        d.rectangle((140,30,230,210),fill="black")
        self.assertEqual(split_two(im)["status"],"unresolved")
        self.assertEqual(split_two(Image.new("RGB",(240,240),"white"))["status"],"unresolved")
