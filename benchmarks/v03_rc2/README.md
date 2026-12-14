# V0.3 RC2 — series semantics and PDF-only bridge

Parent: c8b93f805f9290118c70d712d174fed27a32480d (RC1).
Review-only development checkpoint. No change to main, default geometry,
digitization, or the strict V0.3 acceptance threshold. No new manual gold.

## Implementation

- series_semantics.py associates literal legend identifiers and separated
  color-support components with document-local specimen IDs, recipe edges,
  fixed or variable condition candidates, measurement properties/units,
  and source evidence. The variable curing-age axis is not a fixed age.
  A bounded category-membership proposal is supported when exact x-band
  specimen codes and separated marks align; no tick-value extraction.
- specimen_variants.py recognizes explicit literal derived-recipe
  definitions. Variant identity is distinct from its base. No extrapolation
  of sample naming patterns or dosage mass basis.
- pdf_document.py verifies an embedded first-page DOI and source hash,
  inventories native caption and above-caption graphic candidates, retains
  duplicate/ambiguous rejections, renders local crops, and preserves native
  PDF words and drawing-object coordinates. Uses pdfplumber and PDFium;
  duplicate overlaid caption text is repaired only if two literal copies
  agree. Native figure letters outside embedded image envelopes are retained
  by bounded visible-ink extension. Fully ruled table cells and conservative
  partial rows are supported; no inferred rowspan fill. Partial recipe
  edges remain review_required.
- pdf_semantic_pipeline.py runs the existing semantic/geometry/plot pipeline
  directly on one local PDF and persists the PNG and report. Verification
  reconstructs the source crop, native evidence and visual hashes.
  PDF-only inputs do not need an accompanying HTML/XML or manual crop.
- The evidence model does not equate a color component group with a traced
  data series. Unknown conditions, missing recipe basis, same-color
  collisions, contradictory scopes, and uncertain axes remain unresolved.
  All outputs remain review_required/downstream_eligible=false.

## Development audit

HTML/PMC replay: 38 figures from the existing 15 DOI corpus, 38 valid reports,
31 figure/geometry priorities, 99 regions, 85 caption subject matches,
44 axis observations, 24 series candidates, 17 separated color supports,
4 specimen links, 12 condition links, 1 candidate with the required
association slots filled (A2, flexural strength, variable curing age,
DOI 10.3390/ma16114137 Fig7b), 0 category memberships. The candidate's
experimental/predicted origin is still unspecified; this is not accepted data.
Historical geometry score is byte-identical to RC1: 28/34 correct priorities,
one below-threshold crop, five abstentions, four negatives not split.

PDF-only replay: four existing PDFs, 73 pages, 38 automatically indexed
caption/crop candidates, 38 valid reports verified again against a freshly
opened source, 45 panel/figure regions, 19 series candidates, 1 specimen
link, 8 condition links, 0 complete series candidates. One partial recipe
table produced ten sample codes; a distinct explicit derived sample
definition was retained. Partial recipe cells and unknown chemical/dosage
basis are not filled. Two competing figure candidates are skipped, and eight
unpaired caption-like observations are retained (not counts of distinct
missing figures). Three papers had no usable recipe table. The full article
figure denominator is not independently established.

89 local tests passed, including six new synthetic/adversarial tests.
A pre-existing ResourceWarning in test_rebuild is unchanged. Existing
source corpus was used for development, not independent scientific validation.
Report-generation counts and evidence consistency are NOT precision or recall.

## Run

From repository root, with dependencies in requirements.txt and local
Tesseract where OCR is needed:

```sh
python skills/figure-rebuilt/scripts/pdf_semantic_pipeline.py article.pdf --output new-report-dir
python skills/figure-rebuilt/scripts/scientific_semantics.py article.pdf --output text-graph.json
python benchmarks/run_v03_pdf_audit.py /path/to/one.pdf /path/to/two.pdf --output new-pdf-audit
python benchmarks/run_v03_pipeline.py ../blind-v03-r2 ../blind-v03-r3-labels ../blind-v03-anchor-r4 --output new-html-audit
python benchmarks/score_v03_pipeline_geometry.py new-html-audit ../blind-v03-r2 ../blind-v03-r3-labels ../blind-v03-anchor-r4 --output new-geometry-score.json
```

Full development outputs are stored in Box at
/workspace/figure-development/v03-rc2-results/release.
BOX_REPORTS.sha256 checks 114 generated report/image files.
The repository stores compact audit records and source/code hashes.

## Open blockers

PDF detection is not exhaustive: nonstandard caption placement, scan-only
PDFs, absent/ambiguous embedded DOI, hidden or overlapping PDF layers and
complex tables remain unresolved. Native drawing objects are preserved
but not universally associated with plot series. Figure/caption pairing
is candidate-level only. PDF text extraction can lose subscripts; raw
literal additive evidence is retained without claiming exact chemical
identity or mass basis. Most real legends do not yet match a complete
recipe and conditions. Neutral/hatched styles, line/marker differences,
shared legend ownership, category decoding, complex recipe tables, and
scientific association accuracy remain open. Neither P0 task is claimed
fully solved for arbitrary papers. No V0.4 coordinate/value extraction.
