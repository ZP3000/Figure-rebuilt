# Alpha 2 stage 1 — specimen identity and aligned PDF recipe evidence

Parent: 586691540ca955e032deb0f708a0cc36bdf2f234 (Apache-2.0 main after Alpha 1 merge). The release tag and default behavior of the geometry engine are unchanged. This is a development checkpoint, not a new release or scientific acceptance.

Changes:
- Recipe caption classifier and explicit sample-column header vocabulary; chemical, elemental, oxide and mineral characterization captions are excluded from the expanded recipe class.
- Bounded rectangular native PDF table parser: repeated numeric rows define column centers, not header width; multi-line leaf headers retained; spanning headers remain separately cited, unassigned. Reject ragged/misaligned rows; no blank fill, inferred rowspan, or mass-basis normalization.
- PDF inferred row edges remain review_required. The targeted Wang table's raw percentages are retained, not renormalized.
- Exact typography-only specimen matching (dash variants and whitespace around dash); no case folding, fuzzy spelling or digit substitution. Ambiguous canonical identities rejected. Original legend literal retained.
- Explicit specimen variant definitions can now be obtained from native body paragraphs in JATS/HTML as well as captions, using existing restricted grammar.

Results on unchanged development sources:
- 25 valid HTML documents / 362 figures, 62 -> 77 document-local specimen codes, 51 -> 54 subject-level specimen mention candidates. Two DOI groups gained 5 and 10 codes. One previously saved CAPTCHA HTML remains an input error.
- 38 integrated HTML-linked reports verified, 24 series candidates, specimen links 4 -> 5 (new 2SNS in 10.3390/ma17174218/Fig7c), complete principal-slot candidates unchanged at 1. Historical geometry scores identical to RC1/RC2 (28/34 correct priorities, one wrong, five abstentions, four negative controls not split).
- Targeted PDF-only source 10.3390/ma17194696: prior zero recipe tables, now one table with four specimen codes and 28 literal recipe-cell observations; all four recipe relationships review-required. Fresh original PDF re-index/source verification passed. Full four-PDF image audit not repeated in this checkpoint.
- 96/96 local tests passed including five new tests; existing ResourceWarning remains. No new manual labels or scientific accuracy claim.

Full results in Box /workspace/figure-development/alpha2-identity-results. SHA inventories and compact audits here. For source-only reproduction use benchmarks/audit_semantic_sources.py with the same three existing source directories; for image replay use benchmarks/run_v03_pipeline.py with blind-v03-r2, blind-v03-r3-labels and blind-v03-anchor-r4, then score_v03_pipeline_geometry.py. For targeted PDF text verification use scientific_semantics.py on the original Wang PDF. No runtime LLM. V0.4 remains frozen.

Next: improve visual legend recall and literal identity evidence using native PDF text where present and localized OCR where rasterized; explicit age-series vs category-sample association, shared legends, neutral/line/marker style support. Do not mistake increased roster coverage for accurate series assignment.
