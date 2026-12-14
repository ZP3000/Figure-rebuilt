"""Local command-line entry point for the V0.3 development preview."""
import argparse
import json
import shutil
import sys
from pathlib import Path

VERSION = "0.3.0-alpha.1"
SCRIPTS = Path(__file__).resolve().parent / "skills" / "figure-rebuilt" / "scripts"
sys.path.insert(0, str(SCRIPTS))

def doctor():
    import importlib
    missing = []
    for name in ("numpy", "cv2", "PIL", "pdfplumber", "pypdfium2", "lxml", "pytesseract"):
        try:
            importlib.import_module(name)
        except ImportError:
            missing.append(name)
    if not shutil.which("tesseract"):
        missing.append("Tesseract executable (PATH)")
    return missing

def main(argv=None):
    p = argparse.ArgumentParser(description="Figure-rebuilt Alpha: local, review-only scientific evidence.")
    p.add_argument("--version", action="version", version=VERSION)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor", help="Check Python and OCR dependencies")
    pdf = sub.add_parser("pdf", help="Process a local PDF")
    pdf.add_argument("source", type=Path)
    pdf.add_argument("--output", required=True, type=Path)
    pdf.add_argument("--figure", action="append")
    pdf.add_argument("--doi")
    pdf.add_argument("--dpi", type=int, default=216)
    verify = sub.add_parser("verify-pdf", help="Reverify a single FigN report against its PDF")
    verify.add_argument("source", type=Path)
    verify.add_argument("report_dir", type=Path)
    verify.add_argument("--doi")
    args = p.parse_args(argv)
    if args.command in ("doctor", "pdf"):
        missing = doctor()
        if missing:
            print("Missing dependencies: " + ", ".join(missing), file=sys.stderr)
            return 2
        if args.command == "doctor":
            print("Dependencies available (not scientific validation).")
            return 0
    try:
        if args.command == "verify-pdf":
            from pdf_document import PDFDocument
            from pdf_semantic_pipeline import verify_pdf_figure
            verify_pdf_figure(PDFDocument(args.source, args.doi), args.report_dir)
            print("Source and pixel evidence verified (not scientific validation).")
            return 0
        from pdf_semantic_pipeline import run_article
        figures = {s.upper() for s in args.figure} if args.figure else None
        if not 144 <= args.dpi <= 360:
            raise ValueError("DPI must be between 144 and 360")
        result = run_article(args.source, args.output, args.doi, args.dpi, figures)
        rows = result["rows"]
        valid = sum(row["valid"] for row in rows)
        print(json.dumps({"version": VERSION, "reports": len(rows), "verified": valid,
                          "audit": str(args.output / "audit.json"),
                          "status": "review_required"}, indent=2))
        return 0 if rows and valid == len(rows) else 1
    except Exception as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

if __name__ == "__main__":
    sys.exit(main())
