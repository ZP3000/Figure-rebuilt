"""Release CLI contract; keep scientific acceptance distinct from execution."""
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("alpha_cli",ROOT/"figure_rebuilt.py")
cli=importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)

class AlphaCLI(unittest.TestCase):
    def test_missing_dependency(self):
        with patch.object(cli,"doctor",return_value=["Tesseract"]):
            self.assertEqual(cli.main(["doctor"]),2)
            self.assertEqual(cli.main(["pdf","a.pdf","--output","out"]),2)
    def test_pdf_exit_codes(self):
        with patch.object(cli,"doctor",return_value=[]):
            with patch("pdf_semantic_pipeline.run_article",return_value={"rows":[{"valid":True}]}) as run:
                self.assertEqual(cli.main(["pdf","a.pdf","--output","out","--figure","s1"]),0)
                self.assertEqual(run.call_args.args[-1],{"S1"})
            with patch("pdf_semantic_pipeline.run_article",return_value={"rows":[{"valid":False}]}):
                self.assertEqual(cli.main(["pdf","a.pdf","--output","out"]),1)
            with patch("pdf_semantic_pipeline.run_article",return_value={"rows":[]}):
                self.assertEqual(cli.main(["pdf","a.pdf","--output","out"]),1)
            self.assertEqual(cli.main(["pdf","a.pdf","--output","out","--dpi","100"]),1)
