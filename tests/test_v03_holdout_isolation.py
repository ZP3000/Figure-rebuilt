import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "benchmarks/check_v03_holdout_isolation.py"
SPEC = importlib.util.spec_from_file_location("check_v03_holdout_isolation", SOURCE)
check = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check)


def row(doi, image, fid="figure", pdf=None):
    return dict(id=fid, doi=doi, image_sha256=image * 64,
                pdf_sha256=None if pdf is None else pdf * 64)


class HoldoutIsolationTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.tmp = Path(td.name)

    def manifest(self, name, *rows):
        out = self.tmp / f"{name}.json"
        out.write_text(json.dumps(dict(figures=rows)))
        return out

    def test_new_papers_and_images_pass_supplied_history(self):
        a = self.manifest("candidate", row("10.9999/new", "1"))
        b = self.manifest("previous", row("10.9999/previous", "2"))
        result = check.audit(a, [b])
        self.assertTrue(result["isolated_from_supplied_history"])
        self.assertEqual(result["candidate_distinct_pdf_hashes"], 0)
        self.assertEqual(len(result["history_manifest_sha256"]), 1)

    def test_other_figure_of_the_same_paper_is_exposure(self):
        a = self.manifest("candidate", row(" https://doi.org/10.9999/A%2EB ", "1", "3"))
        b = self.manifest("previous", row("DOI:10.9999/a.b", "2", "4"))
        result = check.audit(a, [b])
        self.assertFalse(result["isolated_from_supplied_history"])
        self.assertEqual(result["overlaps"]["doi"], ["10.9999/a.b"])

    def test_identical_bytes_across_different_dois_flagged(self):
        a = self.manifest("candidate", row("10.9999/a", "A", pdf="2"))
        b = self.manifest("previous", row("10.9999/b", "a", pdf="2"))
        result = check.audit(a, [b])
        self.assertEqual(result["overlaps"], dict(doi=[], image_sha256=["a" * 64],
                                                  pdf_sha256=["2" * 64]))

    def test_development_doi_can_be_recorded_without_a_manifest(self):
        a = self.manifest("candidate", row("10.9999/new", "1"))
        result = check.audit(a, [], ["10.9999/NEW"])
        self.assertFalse(result["isolated_from_supplied_history"])
        with self.assertRaises(ValueError):
            check.audit(a, [])

    def test_invalid_missing_doi_or_fake_hash_fail_closed(self):
        for i, bad in enumerate((row(None, "a"), row("10.9999/a", "z"), row("a", "1"))):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                check.load_manifest(self.manifest(f"invalid{i}", bad))

    def test_duplicate_candidate_images_or_ids_fail_closed(self):
        a = row("10.9999/a", "1", "f1")
        for i, duplicate in enumerate((row("10.9999/b", "1", "f2"), row("10.9999/b", "2", "f1"))):
            with self.subTest(duplicate=duplicate), self.assertRaises(ValueError):
                check.load_manifest(self.manifest(f"duplicate{i}", a, duplicate))

    def test_multiple_figures_from_same_new_paper_are_one_doi(self):
        a = self.manifest("candidate", row("10.9999/a", "1", "f1"),
                          row("10.9999/a", "2", "f2"))
        result = check.audit(a, [], ["10.9999/b"])
        self.assertTrue(result["isolated_from_supplied_history"])
        self.assertEqual(result["candidate_figure_count"], 2)
        self.assertEqual(result["candidate_doi_count"], 1)


if __name__ == "__main__":
    unittest.main()
