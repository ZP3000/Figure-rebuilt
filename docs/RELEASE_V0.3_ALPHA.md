# V0.3 Alpha 1 — development preview

Figure-rebuilt is a local Python-first engine for scientific figure evidence and semantic association. This pre-release is based on V0.3 RC2; it is intended for engineering evaluation, not validated scientific data production. It does not enable automatic coordinate/value reconstruction (V0.4).

## Quick start

Python 3.11 or 3.12 and Tesseract (English language data) are required for the PDF pipeline. Install Tesseract with `sudo apt-get install tesseract-ocr tesseract-ocr-eng` on Ubuntu, or `brew install tesseract` on macOS. On Windows, install Tesseract and add its executable directory to PATH.

```sh
python -m pip install -r requirements.txt
python figure_rebuilt.py doctor
python figure_rebuilt.py pdf paper.pdf --output review-output
python figure_rebuilt.py verify-pdf paper.pdf review-output/Fig1
```

Use an existing figure number for verification. The output directory must not already exist. PDF processing returns nonzero for a failed requested report or no reports, preserving available audit records. A zero exit code means reports were generated, not that every figure was recovered or scientific associations were correct. Review all warnings and omitted candidates in audit.json. No cloud APIs or LLMs are required.

## Implemented

Native PDF and XML/HTML evidence; figure and caption candidates; label-driven panel segmentation; property, axis and legend candidates; document-local sample/recipe and condition candidates; source and image provenance checks. All integrated reports are review-only, downstream_eligible=false.

## Evidence and limitations

RC2 development audit: 38 HTML-linked reports and 38 PDF-only reports from four PDFs (73 pages) were generated and source-verified. These are development samples, not independent validation. Historical geometry replay: 28/34 correct priorities, one below threshold, five abstentions; four negative controls not split. Across the two series audits only one candidate had the principal association slots filled, and its data origin remained unspecified. Scientific accuracy is unvalidated; V0.3 strict acceptance has not passed. See [RC2 audit](../benchmarks/v03_rc2/README.md).

Alpha adds CLI checks, native dependency installation in CI, and release documentation; it does not claim new scientific accuracy. Complex tables, scan-only PDFs, unsupported DOI metadata, complex legends and series identities remain incomplete. Do not use candidate reports as automatically accepted research data.

This repository currently has no explicit software license. Public visibility does not grant redistribution or reuse rights beyond applicable law and platform terms. A license must be selected by the rights holder before describing the project as open source.
