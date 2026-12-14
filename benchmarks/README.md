# V0.2 figure inventory benchmark

## Scope and attribution

- Vaswani et al., *Attention Is All You Need*, arXiv:1706.03762v7. Original paper permits figure reuse in scholarly works with attribution. We retain numeric annotations only.
- Cardaras et al., *A computer vision-based approach for automatically extracting data from bar chart raster images to facilitate meta-analysis of biomedical literature*, PLOS One 21(7):e0347081, 2026, DOI 10.1371/journal.pone.0347081, CC BY. Numeric annotations only.
- PDFs are not distributed in this repository. SHA-256 hashes and expected figure ID, page, region in PDF points are in v02_annotations.json. Download the exact matching source versions into a local corpus directory with the names in the manifest.

## Evaluation and gate

The reference boxes for the first paper are approximate manually inspected visible bounds, and for the second paper are the independently inspected embedded image placement rectangles. All ten original pages and result overlays were visually reviewed; captions were paired by ID and page, and extended caption text is separately tested with synthetic fixtures. This is a two-paper development/regression corpus, NOT a representative blind test: the second paper was held out from the original implementation but its failures informed the fixes.

Run:
```sh
python benchmarks/evaluate_v02.py --corpus /path/to/corpus
FIGURE_REBUILT_CORPUS=/path/to/corpus python -m unittest discover -s tests -v
```

Gate: every figure IoU >= 0.90, maximum absolute edge error <= 10 points, no missed, extra or disjoint figure pairings. Standard CI runs synthetic tests without downloading third-party PDFs; the real-paper test runs when FIGURE_REBUILT_CORPUS is set. JSON metrics capture the before/after records. Baseline reproduction requires the locally saved baseline JSON files (not necessary for current regression). The benchmark does not prove full caption transcription, panel segmentation, scientific accuracy or robustness to all layouts.

## Root causes and changes

Short left-aligned captions did not imply a narrow image column; large aligned raster/vector objects must be considered. Native geometric paths can include white/clipped content or omit labels. Refine candidate regions using rendered visible ink, joining supported regions and adjacent labels. Preserve provenance and rank candidates, not assert pairing. Multiline caption continuation uses line gap and left alignment, stopping at links/paragraph gaps. The code is local Python, no LLM.

Unresolved: figures with captions above or on different pages; no-caption figures; complex multi-column layouts, very pale signals, raster-only/scanned captions, exact caption continuation; repeated/ambiguous figure identifiers. Candidate bounds may omit faint marks. Need additional blind corpus.
