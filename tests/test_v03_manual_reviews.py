import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

from PIL import Image

SOURCE = Path(__file__).resolve().parents[1] / "benchmarks/check_v03_manual_reviews.py"
SPEC = importlib.util.spec_from_file_location("check_v03_manual_reviews", SOURCE)
check = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check)


class ReviewerIntakeTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.tmp = Path(td.name)
        img = self.tmp/"image.png"
        Image.new("RGB", (100, 60), "white").save(img)
        image_sha = check.sha(img.read_bytes())
        caption = "(a) Flexural strength. (b) Compressive strength."
        self.path = self.tmp/"inputs.json"
        self.item = dict(id="figure", image="image.png", image_sha256=image_sha,
                         caption=caption, crop_dimensions_px=[100,60])
        self.path.write_text(json.dumps(dict(figures=[self.item])))
        self.digest, self.items = check.load_inputs(self.path)
        row = dict(id="figure", image_sha256=image_sha, caption_sha256=check.sha(caption.encode()),
                   answerable=True, panels=[
                       dict(label="a", bbox_px=[0,0,48,60], label_bbox_px=[1,1,6,6], caption_span=[4,22]),
                       dict(label="b", bbox_px=[50,0,100,60], label_bbox_px=[51,1,56,6], caption_span=[27,48]),
                   ],shared_regions=[])
        self.a = dict(reviewer_id="A", inputs_sha256=self.digest, figures=[row])
        self.b = copy.deepcopy(self.a)
        self.b["reviewer_id"] = "B"

    def compare(self):
        return check.compare(self.digest,self.items,self.a,self.b)

    def test_agreement_is_not_gold_or_verified_independence(self):
        result = self.compare()
        self.assertEqual(result["disagreements"], [])
        self.assertFalse(result["gold_written"])
        self.assertFalse(result["reviewer_independence_verified"])
        self.assertTrue(result["requires_adjudication"])

    def test_detects_panel_label_and_wording_differences(self):
        p = self.b["figures"][0]["panels"][0]
        p.update(bbox_px=[5,0,45,60],label_bbox_px=[10,10,15,15],caption_span=[5,22])
        self.assertEqual(self.compare()["disagreements"][0]["discrepancies"],
                         ["a:caption_span","a:panel_box","a:label_box"])

    def test_ambiguous_case_can_retain_visible_labels_without_guessing(self):
        self.b["figures"][0].update(answerable=False,reason="Common caption")
        del self.b["figures"][0]["panels"][0]["caption_span"]
        self.assertIn("answerability",self.compare()["disagreements"][0]["discrepancies"])

    def test_out_of_bounds_and_floats_rejected(self):
        for invalid in ([0,0,101,60], [0,0,48.0,60], [0,0,0,60]):
            self.b["figures"][0]["panels"][0]["bbox_px"] = invalid
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                self.compare()

    def test_same_reviewer_rejected(self):
        self.b["reviewer_id"]=" a "
        with self.assertRaisesRegex(ValueError,"different reviewer"):
            self.compare()

    def test_caption_and_review_set_provenance(self):
        self.b["figures"][0]["caption_sha256"]="irrelevant"
        with self.assertRaisesRegex(ValueError,"another caption"):
            self.compare()
        self.b["figures"]=[]
        with self.assertRaisesRegex(ValueError,"incomplete"):
            self.compare()

    def test_shared_caption_cannot_be_distinct_pair(self):
        ps=self.b["figures"][0]["panels"]
        ps[0]["caption_span"]=ps[1]["caption_span"]
        with self.assertRaisesRegex(ValueError,"shared clause"):
            self.compare()

    def test_distinct_but_overlapping_caption_spans_are_not_independent_clauses(self):
        ps = self.b["figures"][0]["panels"]
        ps[0]["caption_span"] = [4, 29]
        with self.assertRaisesRegex(ValueError, "overlapping spans"):
            self.compare()

    def test_adjacent_half_open_caption_spans_do_not_overlap(self):
        ps = self.b["figures"][0]["panels"]
        ps[0]["caption_span"] = [4, 22]
        ps[1]["caption_span"] = [22, 48]
        result = self.compare()
        self.assertEqual(result["disagreements"][0]["discrepancies"], ["b:caption_span"])

    def test_separate_copies_check_both_pngs(self):
        second = self.tmp / "second"
        second.mkdir()
        manifest = second / self.path.name
        manifest.write_bytes(self.path.read_bytes())
        img = second / self.item["image"]
        img.write_bytes((self.tmp / self.item["image"]).read_bytes())
        self.assertEqual(check.load_package_pair(self.path, manifest), (self.digest, self.items))
        img.write_bytes(b"edited after packet assembly")
        with self.assertRaisesRegex(ValueError, "checksum"):
            check.load_package_pair(self.path, manifest)
        img.write_bytes((self.tmp / self.item["image"]).read_bytes())
        manifest.write_bytes(self.path.read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "same frozen manifest"):
            check.load_package_pair(self.path, manifest)
        with self.assertRaisesRegex(ValueError, "separate reviewer"):
            check.load_package_pair(self.path, self.path)

    def test_file_tampering_rejected(self):
        (self.tmp/"image.png").write_bytes(b"replaced")
        with self.assertRaisesRegex(ValueError,"checksum"):
            check.load_inputs(self.path)

    def test_group_scope_can_be_shared_but_remains_separate_from_individual_spans(self):
        self.item["caption"]+=" C-S-H and M-S-H."
        self.path.write_text(json.dumps(dict(figures=[self.item])))
        self.digest,self.items=check.load_inputs(self.path)
        start=self.item["caption"].index("C-S-H")
        alt=self.item["caption"].index("M-S-H")
        for review in (self.a,self.b):
            review["inputs_sha256"]=self.digest
            row=review["figures"][0]
            row["caption_sha256"]=check.sha(self.item["caption"].encode())
            for panel in row["panels"]:
                panel["semantic_scope_span"]=[start,start+5]
        self.assertEqual(self.compare()["disagreements"],[])
        panel=self.b["figures"][0]["panels"][1]
        panel["semantic_scope_span"]=[alt,alt+5]
        self.assertEqual(self.compare()["disagreements"][0]["discrepancies"],
                         ["b:semantic_scope_span"])
        panel["semantic_scope_span"]=[5,10]
        with self.assertRaisesRegex(ValueError,"scope overlaps"):
            self.compare()
        panel["semantic_scope_span"]=[alt,alt+50]
        with self.assertRaisesRegex(ValueError,"invalid semantic scope"):
            self.compare()
