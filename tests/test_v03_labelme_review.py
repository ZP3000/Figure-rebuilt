from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"benchmarks"))
from compare_v03_labelme_reviews import compare

class LabelmeReviewTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pack = Path(tmp.name)
        for reviewer in ("reviewer-a", "reviewer-b"):
            folder = self.pack/reviewer
            folder.mkdir()
            Image.new("L", (100, 60)).save(folder/"figure.png")
        source = self.pack/"reviewer-a"/"figure.png"
        (self.pack/"manifest.json").write_text(json.dumps([
            dict(figure_id="example",image="figure.png",sha256=sha256(source.read_bytes()).hexdigest())]))

    def write(self, who, boxes, width=100):
        payload = dict(imagePath="figure.png",imageWidth=width,imageHeight=60,
                       shapes=[dict(label=k,shape_type="rectangle",points=p) for k,p in boxes])
        (self.pack/who/"figure.json").write_text(json.dumps(payload))

    def test_missing_files_are_not_empty_completed_reviews(self):
        result = compare(self.pack)
        self.assertEqual(result["both_completed"],0)
        self.assertIs(result["creates_gold"],False)

    def test_agreements_missing_labels_and_different_boxes(self):
        self.write("reviewer-a", [("a",[[1,1],[10,10]]),("B",[[10,1],[20,10]]),("c",[[20,1],[30,10]])])
        self.write("reviewer-b", [("A",[[10,10],[1,1]]),("b",[[30,1],[40,10]])])
        result = compare(self.pack)
        self.assertEqual(result["both_completed"],1)
        self.assertEqual(result["agreement_candidates"],1)
        self.assertEqual(result["disagreements"],2)
        self.assertEqual(result["figures"][0]["labels"][2]["verdict"],"missing_from_one_review")

    def test_rejects_wrong_grid_hash_and_duplicate_identity(self):
        self.write("reviewer-a", [], width=99)
        with self.assertRaisesRegex(ValueError,"coordinate grid"):
            compare(self.pack)
        self.write("reviewer-a", [("a",[[1,1],[10,10]]),("A",[[20,2],[30,10]])])
        with self.assertRaisesRegex(ValueError,"duplicate"):
            compare(self.pack)
        self.write("reviewer-a", [])
        (self.pack/"reviewer-b"/"figure.png").write_bytes(b"not the original")
        with self.assertRaisesRegex(ValueError,"hash mismatch"):
            compare(self.pack)
