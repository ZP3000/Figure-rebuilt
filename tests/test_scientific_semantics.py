"""Synthetic invariants and counterexamples; no manual figure annotation."""
import copy,json,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skills/figure-rebuilt/scripts"))
from scientific_semantics import associate,verify_source
from semantic_schema import validate,canonical
from document_index import DocumentIndex
from semantic_caption import parse_caption,field_candidates
from specimen_registry import mentions,expand_cells,codes_from_cell

JATS="""<article><front><article-meta><article-id pub-id-type="doi">10.1234/test</article-id></article-meta></front><body>
<p>See <xref ref-type="fig" rid="f1">Figure 1</xref> for S10 and S20.</p>
<fig id="f1"><label>Figure 1.</label><caption><p>(a) Compressive strength (MPa) of S10 at 28 d; (b) flexural strength ratio of S20 at 3 d and 28 d. Note: S30 is a reference.</p></caption></fig>
<fig id="f2"><label>Figure 2.</label><caption><p>Predicted and experimental compressive strength (MPa).</p></caption></fig>
<fig id="f3"><label>Figure 3.</label><caption><p>(a) and (b) strength.</p></caption></fig>
<table-wrap id="t1"><label>Table 1</label><caption><p>Mix proportions of specimens.</p></caption><table>
<thead><tr><th rowspan="2">Sample</th><th colspan="2">Raw material/g</th><th rowspan="2">W/B</th></tr><tr><th>GGBS</th><th>FA</th></tr></thead>
<tbody><tr><td>S10</td><td>80</td><td>20</td><td rowspan="2">0.4</td></tr><tr><td>S20 (S21, S22)</td><td>70</td><td>30</td></tr><tr><td>S30</td><td>60</td><td>40</td><td>0.5</td></tr></tbody>
</table></table-wrap>
</body></article>"""
def fields(s):
    p=parse_caption(s)
    subs=p["subjects"] or {"figure":dict(local=p["whole"],group_scopes=[])}
    return {k:field_candidates(v,p["common"]) for k,v in subs.items()}
class SemanticsTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.p=Path(self.tmp.name)/"test.xml";self.p.write_text(JATS)
    def index(self):return DocumentIndex(self.p)
    def test_jats_roundtrip_and_exact_source(self):
        i=self.index();r=associate(i)
        self.assertTrue(verify_source(i,r));self.assertEqual(canonical(r),canonical(associate(i)))
        self.assertTrue(validate(json.loads(json.dumps(r))))
        self.assertFalse(r["downstream_eligible"]);self.assertFalse(r["numeric_data_extracted"])
        self.assertEqual(r["specimen_registry_count"],5)
        f=r["figures"][0];a,b=f["subjects"]
        self.assertEqual(a["properties"],["compressive_strength"])
        self.assertEqual(a["quantity_role"],"absolute_candidate")
        self.assertEqual(b["quantity_role"],"relative_candidate")
        self.assertEqual(b["duration_role"],"comparison_or_ratio_duration")
        self.assertEqual([m["code"] for m in a["specimen_mentions"]],["S10"])
        self.assertEqual([m["code"] for m in b["specimen_mentions"]],["S20"])
        self.assertEqual(len(f["notes"]),1);self.assertEqual(f["body_reference_count"],1)
        self.assertEqual(r["figures"][2]["subjects"],[])
        self.assertFalse(any(e["kind"]=="series_represents" for e in r["edges"]))
    def test_rowspan_and_shared_recipe_not_same_specimen(self):
        r=associate(self.index());nodes={n["id"]:n for n in r["nodes"]}
        recipes={nodes[e["source"]]["code"]:e["target"] for e in r["edges"] if e["kind"]=="defined_in_table"}
        self.assertEqual(recipes["S20"],recipes["S21"]);self.assertEqual(recipes["S21"],recipes["S22"])
        row=nodes[recipes["S20"]]
        self.assertEqual(next(c["value"] for c in row["cells"] if c["header"]=="W/B"),"0.4")
        self.assertEqual(next(c["explicit_rowspan"] for c in row["cells"] if c["header"]=="W/B"),2)
        self.assertEqual(next(c["value"] for c in row["cells"] if c["header"]=="Raw material/g / GGBS"),"70")
    def test_cross_document_names_do_not_merge(self):
        a=associate(self.index())
        self.p.write_text(JATS.replace("10.1234/test","10.1234/other"))
        b=associate(self.index())
        x={n["id"] for n in a["nodes"] if n["kind"]=="Specimen"}
        y={n["id"] for n in b["nodes"] if n["kind"]=="Specimen"}
        self.assertFalse(x&y)
    def test_source_change_and_tampering(self):
        i=self.index();r=associate(i);bad=copy.deepcopy(r);bad["sources"][0]["text"]="fabrication"
        with self.assertRaises(ValueError):validate(bad)
        self.p.write_text(JATS+" ")
        with self.assertRaises(ValueError):verify_source(i,r)
        with self.assertRaises(ValueError):DocumentIndex(self.p,"10.1234/wrong")
    def test_duplicate_recipe_is_review(self):
        self.p.write_text(JATS.replace("</tbody>","<tr><td>S10</td><td>50</td><td>50</td><td>0.5</td></tr></tbody>"))
        r=associate(self.index());self.assertEqual(r["specimen_registry_ambiguous"],1)
        n=next(x["id"] for x in r["nodes"] if x.get("code")=="S10")
        es=[e for e in r["edges"] if e["source"]==n and e["kind"]=="defined_in_table"]
        self.assertEqual(len(es),2);self.assertTrue(all(e["status"]=="review_required" for e in es))
    def test_ratio_predictor_not_relative_strength(self):
        q=fields("Effect of GGBS/FA mass ratio on compressive strength.")["figure"]
        self.assertEqual(q["quantity_role"],"unspecified")
        q=fields("Strength ratio between 3 days and 28 days ((a) flexural strength ration between 3 days and 28 days; (b) compressive strength ration between 3 days and 28 days).")
        self.assertTrue(all(v["quantity_role"]=="relative_candidate" for v in q.values()))
    def test_role_dimension_and_origin_conflicts(self):
        q=fields("(a) Relative compressive strength (MPa); (b) compressive strength (mm).")
        self.assertIn("relative_vs_pressure_unit",q["a"]["conflicts"])
        self.assertIn("strength_unit_dimension_conflict",q["b"]["conflicts"])
        q=fields("Predicted and experimental compressive strength.")["figure"]
        self.assertEqual(q["data_origin"],"mixed_or_conflicting")
        self.assertIn("mixed_data_origin",q["conflicts"])
        q=fields("Compressive strength of specimens with 20% FA.")["figure"]
        self.assertEqual(q["unit_candidates"],[])
    def test_modality_and_duration(self):
        q=fields("XRD and Activity of SSA and GGBS: (a) XRD; (b) activity.")
        self.assertEqual([x["value"] for x in q["b"]["properties"]],["activity_unspecified"])
        p=parse_caption("FTIR spectra of different samples at different curing times: (a) 3 d (b) 7 d (c) 28 d.")
        self.assertEqual(p["compiler_status"],"explicit_clause_candidates")
        q=field_candidates(p["subjects"]["c"],p["common"])
        self.assertEqual(q["durations"][0]["normalized_hours"],672)
    def test_case_and_token_boundaries(self):
        hits=mentions("A1 A10 A1.5 A1-2 a1 A1.",{"A1":{},"A10":{}})
        self.assertEqual([x["code"] for x in hits],["A1","A10","A1"])
        self.assertEqual(codes_from_cell("A3 (B3, C3)"),["A3","B3","C3"])
        self.assertEqual(codes_from_cell("A3 (optimized sample)"),[])
    def test_bad_span_rejected(self):
        rows=[dict(header=True,cells=[dict(rowspan=2,colspan=1)])]
        with self.assertRaises(ValueError):expand_cells(rows)
    def test_html_h5_and_native_reference(self):
        p=self.p.with_suffix(".html")
        p.write_text('<html><head><meta name="citation_doi" content="10.1234/test"></head><body><article><p><a href="#f1">Fig. 1</a></p><figure id="f1"><h5>Figure 1.</h5><figcaption>Compressive strength (MPa).</figcaption></figure></article></body></html>')
        i=DocumentIndex(p);r=associate(i)
        self.assertTrue(verify_source(i,r));self.assertEqual(r["figures"][0]["body_reference_count"],1)
        self.assertEqual(r["figures"][0]["subjects"][0]["quantity_role"],"absolute_candidate")

    def test_heading_only_and_numeric_heading(self):
        p=self.p.with_suffix(".html")
        p.write_text('<html><head><meta name="citation_doi" content="10.1234/test"></head><body><article><figure id="f1"><h5>Fig 1. FT-IR spectra.</h5></figure><figure id="fig2"><h4>2.</h4><figcaption>Compressive strength (MPa).</figcaption></figure><figure id="fig3"><h4>4.</h4><figcaption>Unmatched identifier.</figcaption></figure></article></body></html>')
        i=DocumentIndex(p);r=associate(i)
        self.assertTrue(verify_source(i,r))
        self.assertEqual([f["figure_id"] for f in r["figures"]],["1","2"])
        self.assertEqual(r["figures"][0]["subjects"][0]["properties"],["ftir"])
        self.assertEqual(len(r["skipped_figures"]),1)
    def test_suffix_whitespace_repair_preserves_literal_span(self):
        p=parse_caption("SEM pictures of C (a), LS (b) and CS (c).")
        self.assertEqual(p["compiler_status"],"explicit_clause_candidates")
        for v in p["subjects"].values():
            a,b=v["local"]["span"]
            self.assertEqual(p["caption"][a:b],v["local"]["text"])
    def test_input_is_not_article(self):
        p=self.p.with_suffix(".html")
        p.write_text("<html><body>Access denied</body></html>")
        with self.assertRaises(ValueError):DocumentIndex(p)

if __name__=="__main__":unittest.main()
