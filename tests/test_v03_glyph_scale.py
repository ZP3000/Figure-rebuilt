from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/figure-rebuilt/scripts"))
import panel_glyphs as glyphs

def failure():
    return dict(status="review_required", candidates=[], families=[],
                reason="glyph_group_insufficient_visual_support")

def hit(labels="abc"):
    return dict(status="glyph_group_candidate", reason=None, families=[],
                candidates=[dict(label=ch, bbox_px=[20+x, 30, 30+x, 40],
                    support_bbox_px=[18+x, 28, 32+x, 42])
                    for x,ch in enumerate(labels)])

class TestGlyphScale(unittest.TestCase):
    def setUp(self):
        self.image = Image.new("RGB", (1600, 800), "white")
        self.geometry = {"dense_cores": [[10,20,300,350], [310,20,600,350], [610,20,900,350]]}

    def test_prefers_unmodified_native_result(self):
        with patch.object(glyphs, "_match_glyph_group_at_scale", return_value=hit()) as match:
            result = glyphs.match_glyph_group(self.image, set("abc"), self.geometry)
        self.assertEqual(match.call_count, 1)
        self.assertNotIn("scale_attempts", result)

    def test_maps_scaled_glyph_and_support_in_original_pixels(self):
        with patch.object(glyphs, "_match_glyph_group_at_scale",
                          side_effect=[failure(), failure(), hit(), failure(), failure(), failure(), failure()]) as match:
            result = glyphs.match_glyph_group(self.image, set("abc"), self.geometry)
        self.assertEqual(result["chosen_search_scale"], .5)
        self.assertEqual(result["candidates"][0]["bbox_px"], [40,60,60,80])
        self.assertEqual(result["candidates"][0]["support_bbox_px"], [36,56,64,84])
        self.assertEqual(result["candidates"][0]["source"], "coherent_local_glyph_templates")
        self.assertEqual(match.call_args_list[2].args[2]["dense_cores"][0], [5,10,150,175])

    def test_abstains_when_scales_conflict(self):
        with patch.object(glyphs, "_match_glyph_group_at_scale",
                          side_effect=[failure(), hit(), hit("bac"), failure(), failure(), failure(), failure()]):
            result = glyphs.match_glyph_group(self.image, set("abc"), self.geometry)
        self.assertEqual(result["reason"], "conflicting_glyph_evidence_across_scales")
        self.assertEqual(result["candidates"], [])

    def test_skips_fallback_for_small_image_and_invalid_geometry(self):
        invalid = {**failure(), "reason":"heterogeneous_dense_regions"}
        with patch.object(glyphs, "_match_glyph_group_at_scale",
                          side_effect=[failure(), invalid]) as match:
            glyphs.match_glyph_group(Image.new("L",(500,300)), set("abc"), self.geometry)
            glyphs.match_glyph_group(self.image, set("abc"), self.geometry)
        self.assertEqual(match.call_count, 2)

    def test_half_open_boxes_clip_and_round_outward(self):
        self.assertEqual(glyphs._box_to_source([-1, 2, 51, 31], .5, .6, 100, 50),
                         [0,3,100,50])
