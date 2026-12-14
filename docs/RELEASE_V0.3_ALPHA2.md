# V0.3 Alpha 2 — development preview

Local, deterministic scientific figure evidence engine, Apache-2.0. This
preview improves the association of specimen identities, native PDF table
evidence, legends and plot categories. It is not an independently validated
scientific data extractor. Numerical digitization (V0.4) remains disabled.

## Quick start

Python 3.11 or 3.12 and Tesseract English OCR data are required. See the
[installation guide](RELEASE_V0.3_ALPHA.md) for platform-specific dependencies.
The project now includes an explicit Apache-2.0 license (LICENSE, NOTICE).

```sh
python -m pip install -r requirements.txt
python figure_rebuilt.py --version
python figure_rebuilt.py doctor
python figure_rebuilt.py pdf paper.pdf --output results
python figure_rebuilt.py verify-pdf paper.pdf results/Fig1
```

## Changes since Alpha 1

- Expanded specimen identity and aligned native PDF recipe-row evidence.
- Bounded multi-column legend localization, local OCR variants and
  native PDF text corroboration. Conflicting readings remain review-only.
- Experimental isolated marker geometry and neutral stroke support.
- Shared duration legend and rotated category-label evidence.
- Conservative texture-to-category-to-duration proposals with source hashes.

## Verification and limitations

104 local tests passed. Same-source development regressions cover 25 valid
HTML articles, 38 HTML-linked figures and four PDFs (73 pages; 38 valid
reports). All generated figure reports were source-verified. In the
38-image replay: 40 local legend candidates, 9 competing-reading entries,
8 specimen links, 26 condition candidates, two principal-slot series
candidates and 22 separate shared-texture/category membership candidates.
These are not precision/recall metrics. Real-paper native legend,
isolated-marker and neutral stroke support did not contribute new matches
in this corpus; bounded synthetic tests verify those paths. Full style,
complex tables and scientific association accuracy remain open.

Historical geometry score is unchanged (28/34 correct review priorities,
one below-threshold crop, five abstentions, four negative controls not
split). Strict V0.3 acceptance is not passed. No V0.4 extraction. All
integrated outputs remain review_required/downstream_eligible=false.

Development audits: [identity](../benchmarks/alpha2_identity/README.md)
and [legends/categories](../benchmarks/alpha2_legend/README.md).
