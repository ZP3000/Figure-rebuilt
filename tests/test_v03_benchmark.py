"""Blind benchmark scorer: wrong pairing and shared content are failures."""
import copy
import hashlib
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"benchmarks"))
from evaluate_v03 import score
from test_panel_layout import example
from panel_layout import analyze


class ScoreTest(unittest.TestCase):
    def fixture(self):
        im,labels,_=example()
        caption="Figure 1. (a) strength; (b) flow."
        digest=hashlib.sha256(caption.encode("utf-8")).hexdigest()
        r=analyze(im,caption,labels)
        self.assertEqual(r["status"],"candidate_requires_independent_review")
        # Simulated detector output for scoring regression, not real blind data.
        prediction={"mode":"ocr_only_no_gold_hints","inputs_sha256":"fixture",
                    "figures":[{"id":"f","image_sha256":"fixture-image",
                        "caption_sha256":digest,"result":r}]}
        gold={"inputs_sha256":"fixture","figures":[{"id":"f",
              "image_sha256":"fixture-image","caption_sha256":digest,
              "answerable":True,"panels":[
              {"label":"a","bbox_px":[15,18,150,156],
               "label_bbox_px":[18,18,25,27],"caption_text":"strength"},
              {"label":"b","bbox_px":[171,18,285,156],
               "label_bbox_px":[174,18,181,27],"caption_text":"flow."}]}]}
        return prediction,gold

    def test_correct_and_wrong_pair(self):
        p,g=self.fixture()
        self.assertTrue(score(p,g)["passed"])
        bad=copy.deepcopy(p)
        panels=bad["figures"][0]["result"]["layouts"][0]
        panels[0]["caption_clause"],panels[1]["caption_clause"]=panels[1]["caption_clause"],panels[0]["caption_clause"]
        r=score(bad,g)
        self.assertFalse(r["passed"]);self.assertEqual(r["incorrect_candidates"],1)

    def test_shared_and_abstain(self):
        p,g=self.fixture()
        g["figures"][0]["shared_regions"]=[dict(bbox_px=[20,40,30,50],role="legend")]
        r=score(p,g);self.assertFalse(r["passed"])
        self.assertTrue(r["rows"][0]["shared_intrusions"])
        p["figures"][0]["result"]["status"]="review_required"
        r=score(p,g);self.assertFalse(r["passed"])
        self.assertEqual(r["abstained"],1);self.assertEqual(r["incorrect_candidates"],0)

    def test_hash_and_hints_rejected(self):
        p,g=self.fixture()
        g["inputs_sha256"]="changed"
        with self.assertRaises(ValueError):score(p,g)
        p,g=self.fixture()
        p["figures"][0]["result"]["expected_source"]="caller_hint"
        with self.assertRaises(ValueError):score(p,g)

    def test_caption_checksum_covers_literal_even_when_abstaining(self):
        for status in ("candidate_requires_independent_review", "review_required"):
            p,g=self.fixture()
            result=p["figures"][0]["result"]
            result["status"]=status
            result["caption_evidence"]["caption"]=result["caption_evidence"]["caption"].removeprefix("Figure 1. ")
            with self.subTest(status=status), self.assertRaisesRegex(ValueError, "literal caption checksum mismatch"):
                score(p,g)

    def test_invalid_gold_cannot_hide_behind_abstention(self):
        for mutation in ("duplicate-label", "missing-panel", "not-reviewed"):
            p,g=self.fixture()
            p["figures"][0]["result"]["status"]="review_required"
            row=g["figures"][0]
            if mutation=="duplicate-label":
                row["panels"][1]["label"]="a"
            elif mutation=="missing-panel":
                row["panels"].pop()
            else:
                row["answerable"]=None
            with self.subTest(mutation=mutation), self.assertRaisesRegex(ValueError, "gold (panel set|answerability)"):
                score(p,g)

    def test_correct_text_without_valid_source_span_is_not_creditable(self):
        for mutation in ("swapped", "outside", "missing", "float"):
            p,g=self.fixture()
            panels=p["figures"][0]["result"]["layouts"][0]
            clause=panels[0]["caption_clause"]
            if mutation=="swapped":
                clause["clause_span"]=panels[1]["caption_clause"]["clause_span"]
            elif mutation=="outside":
                clause["clause_span"]=[1000,1005]
            elif mutation=="missing":
                del clause["clause_span"]
            else:
                clause["clause_span"]=[float(v) for v in clause["clause_span"]]
            r=score(p,g)
            with self.subTest(mutation=mutation):
                self.assertFalse(r["passed"])
                self.assertEqual(r["incorrect_candidates"],1)
                self.assertFalse(r["rows"][0]["panels"][0]["caption_match"])

    def test_identical_sample_tokens_do_not_override_required_material_scope(self):
        from caption_compiler import compile_caption
        p,g=self.fixture()
        caption="Figure 2. Images ((a), and (b): C-S-H synthesized from CGA and CGB, respectively)."
        evidence=compile_caption(caption)
        p["schema_version"]="0.3-modular"
        prow,grow=p["figures"][0],g["figures"][0]
        prow["caption_sha256"]=grow["caption_sha256"]=hashlib.sha256(caption.encode()).hexdigest()
        result=prow["result"]
        result["caption_evidence"]=evidence
        for panel,target in zip(result["layouts"][0],grow["panels"]):
            panel["caption_clause"]=evidence["clauses"][panel["label"]]
            target["caption_text"]=panel["caption_clause"]["text"]
        grow["semantic_groups"]={"a":"C-S-H","b":"C-S-H"}
        self.assertTrue(score(p,g)["passed"])
        for wrong in ("M-S-H","S-H"):
            with self.subTest(wrong=wrong):
                grow["semantic_groups"]["a"]=wrong
                report=score(p,g)
                self.assertEqual(report["incorrect_candidates"],1)
                self.assertFalse(report["rows"][0]["panels"][0]["caption_match"])
