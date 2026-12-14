# Third-party dependency licenses

Figure-rebuilt itself is licensed under Apache-2.0 (see ../LICENSE).
It depends on the following third-party packages, which are not
redistributed in this repository and remain under their own licenses.
This list covers direct dependencies declared in requirements.txt;
transitive dependencies carry their own notices in their distributions.

| Dependency | License |
|---|---|
| NumPy | BSD-3-Clause (with bundled components under their own notices) |
| OpenCV (opencv-python-headless) | Apache-2.0 |
| Pillow | MIT-CMU |
| python-pptx | MIT |
| pytesseract | Apache-2.0 |
| Tesseract OCR (external executable) | Apache-2.0 |
| pdfplumber | MIT |
| lxml | BSD-3-Clause |
| pypdfium2 | Apache-2.0 / BSD-3-Clause |
| VTracer (optional) | MIT |

Referenced but not vendored or redistributed: Fig2Slide (Apache-2.0),
Image-to-PPT (Apache-2.0), VTracer (MIT). WebPlotDigitizer (AGPL-3.0)
was used as an algorithmic reference only; no code was copied.
