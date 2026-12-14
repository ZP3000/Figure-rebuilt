import importlib.util
from pathlib import Path
import unittest

SOURCE = (Path(__file__).resolve().parents[1] / "benchmarks" /
          "dot_v03_glyph_scale" / "diagnose_label_box_extent.py")
SPEC = importlib.util.spec_from_file_location("diagnose_label_box_extent", SOURCE)
audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit)


class LabelBoxExtentTests(unittest.TestCase):
    def test_same_size_offset_can_be_rescued_by_translation(self):
        result = audit.metrics([20, 20, 24, 24], [0, 0, 4, 4])
        self.assertEqual(result["actual_iou"], 0.0)
        self.assertEqual(result["translation_ceiling"], 1.0)
        self.assertFalse(result["extent_mismatch_needed"])

    def test_equal_area_does_not_imply_same_extent(self):
        result = audit.metrics([0, 0, 2, 8], [0, 0, 8, 2])
        self.assertAlmostEqual(result["translation_ceiling"], 1/7, places=6)
        self.assertTrue(result["extent_mismatch_needed"])

    def test_upper_bound_is_attainable_with_shift_and_no_resizing(self):
        result = audit.metrics([20, 30, 23, 32], [9, 0, 14, 4])
        aligned = audit.metrics([9, 0, 12, 2], [9, 0, 14, 4])
        self.assertLess(result["actual_iou"], result["translation_ceiling"])
        self.assertEqual(result["translation_ceiling"], aligned["actual_iou"])

    def test_exact_acceptance_boundary_is_not_rejected(self):
        self.assertFalse(audit.metrics([0, 0, 2, 4], [0, 0, 4, 4])["extent_mismatch_needed"])

    def test_projection_uses_all_four_corners_and_separate_axis_scales(self):
        self.assertEqual(audit.project([1, 3, 5, 7], [[1, -1, 2], [1, 2, 0]],
                                       [100, 200], [200, 600]), [-8, 21, 8, 57])

    def test_invalid_geometry_fails_closed(self):
        for box in ([0, 0, 0, 1], [0, 0, float("inf"), 1], [0, 0, 1, float("nan")]):
            with self.subTest(box=box), self.assertRaises(ValueError):
                audit.metrics(box, [0, 0, 1, 1])


if __name__ == "__main__":
    unittest.main()
