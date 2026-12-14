# Alpha 2 legend and category development audit

Parent 4a5d08b4ebbf11dd119eeeba4051ffd81ecbd6fb (specimen identity stage).
No runtime LLM, no external APIs, no numerical reconstruction or coordinate calibration.
All outputs are review candidates, not accepted scientific data.

## Changes
- legend_grid: bounded aligned horizontal stroke groups, multiple columns, localized multi-PSM OCR and binary variants, native PDF word projections with visible-ink checks. Retain conflicting readings; don't choose using the sample roster.
- marker_style: filled isolated square, triangle and circle candidate geometry for same-color markers. Same-shape, tiny, outlined and connected line/marker groups remain unresolved. Neutral long nonhorizontal component support is experimental.
- shared_legend: detached duration-swatch bands, texture fingerprints and rotated x-band text with inverse affine source polygons. A complete detected band is not proof of exhaustive legend recovery.
- bar_texture: compare two disjoint interior windows against swatch luminance and directional descriptors, reject competing distances, no order/count-based style assignment. A full unique caption-local sample roster and observed spatial anchors are required before a shared texture/category candidate. No bar heights or tick values.
- v03_pipeline: explicit conflict flags, shared region and panel evidence links, source/pixel hash verification, review-only exports.

## Regression
38 existing HTML-linked images, 38 valid reports, 40 local legend candidates (24 before Alpha 2), 9 competing readings, 19 style-supported candidates, 8 specimen links, 26 condition candidates, 2 principal-slot series candidates, 7 shared legend entries, 19 rotated category candidates, 22 shared texture memberships. The 22 are separate per-category candidates, NOT 22 complete traced series. The primary shared-legend example is DOI 10.1038/s41598-018-34851-4 Fig4; no independent manual truth was added. The two top panels have complete explicit category lists; bottom panels do not. Matches are limited to subsets of 7, 90 and 180 days. White outline and other stripe/hatch types remain unresolved. No claim of precision/recall.

Four existing PDFs / 73 pages, 38 valid reports reverified using freshly opened original sources, 19 series candidates, one specimen link, zero principal-slot complete series. Two PDF table candidates (one additional table relative to RC2, all recovered PDF rows remain review-only). Native PDF legend contribution on these real papers: zero; a controlled vector PDF test recovers both native legend literals, retaining competing OCR. Real-paper marker and neutral style support counts are zero; synthetic cases verify bounded capabilities only.

Historical geometry score unchanged: 28/34 correct, 1 below threshold, 5 abstained, 4 negative controls not split. 104 local tests pass, including 8 new tests, and 5 earlier Alpha 2 identity tests. Pre-existing ResourceWarning remains. No independent scientific acceptance; no new manual annotation. V0.4 remains frozen.

## Reproduce
Use the existing corpus directories and the scripts:
- benchmarks/run_v03_pipeline.py
- benchmarks/score_v03_pipeline_geometry.py
- benchmarks/run_v03_pdf_audit.py

Full final output files in Box /workspace/figure-development/alpha2-legend-results/release (114 source-linked report/image files checked by BOX_OUTPUTS.sha256). Compact summary, audit files and code hashes archived here. Alpha 2 identity audit is in benchmarks/alpha2_identity.
