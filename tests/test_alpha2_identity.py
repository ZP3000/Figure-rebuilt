"""Alpha 2 checkpoint: table/identity safety contracts, synthetic inputs."""
import sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skills/figure-rebuilt/scripts"))
from pdf_aligned_table import recover
from specimen_registry import KEY,is_recipe_caption
from series_semantics import code_match,explicit_id
from document_index import DocumentIndex
from scientific_semantics import associate,verify_source

def w(t,x,y,width=10):
    return dict(text=t,x0=x,top=y,x1=x+width,bottom=y+8)

def fixture():
    header=[w("Materials",20,5,35),w("Binder",90,5,30),w("Number",20,17,35),
            w("Slag",70,17,20),w("FA",130,17,12),w("Water/g",182,17,34)]
    body=[]
    for i in range(4):
        y=34+14*i
        body.extend([w("A"+str(i),32,y),w("80%",74,y,12),w("20%",130,y,12),w("100",194,y,10)])
    return header+body

class AlignedTests(unittest.TestCase):
    def test_recipe_caption_boundary(self):
        self.assertTrue(is_recipe_caption("Table 2. Ternary cement mix design."))
        self.assertTrue(is_recipe_caption("Compositions of cement paste and lightweight composite (% by mass)."))
        self.assertFalse(is_recipe_caption("Chemical composition of cement paste (wt%)."))
        self.assertFalse(is_recipe_caption("EDS composition of concrete."))
    def test_typographic_matching_not_edit_distance(self):
        self.assertEqual(code_match("FA – 10",["FA-10"]),"FA-10")
        self.assertIsNone(code_match("FA-1O",["FA-10"]))
        self.assertIsNone(code_match("fa-10",["FA-10"]))
        self.assertIsNone(code_match("FA-10",["FA-10","FA–10"]))
        self.assertEqual(explicit_id("FA – 10 (28 d)",{"FA-10":"id"})[0],"FA-10")
        self.assertEqual(explicit_id("FA-100",{"FA-10":"id"}),(None,None))
    def test_rectangular_header_and_rows(self):
        m=recover(fixture(),30,KEY)
        self.assertIsNotNone(m)
        self.assertEqual([w["text"] for w in m["header"][0]],["Materials","Number"])
        self.assertEqual(len(m["rows"]),4)
        self.assertEqual(m["rows"][2][0][0]["text"],"A2")
    def test_missing_or_misaligned_cells_abstain(self):
        v=fixture()
        self.assertIsNone(recover(v[:-1],30,KEY))
        v[-1]=w("100",165,76)
        self.assertIsNone(recover(v,30,KEY))
    def test_body_variant_definition(self):
        raw="""<article><front><article-meta><article-id pub-id-type="doi">10.1234/variant</article-id></article-meta></front><body>
        <p>LB-1.0-C represents the incorporation of 1.0% BaCl2 into A1 using the C mixing method.</p>
        <table-wrap id="t1"><caption><p>Mix proportions.</p></caption><table><thead><tr><th>Code</th><th>Slag</th></tr></thead><tbody><tr><td>A1</td><td>100</td></tr></tbody></table></table-wrap>
        <fig id="f1"><label>Figure 1.</label><caption><p>Compressive strength of LB-1.0-C.</p></caption></fig>
        </body></article>"""
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"fixture.xml";p.write_text(raw)
            i=DocumentIndex(p);r=associate(i)
            self.assertTrue(verify_source(i,r))
            codes={n["code"] for n in r["nodes"] if n["kind"]=="Specimen"}
            self.assertEqual(codes,{"A1","LB-1.0-C"})
            self.assertTrue(any(e["kind"]=="defined_as_variant" for e in r["edges"]))

if __name__=="__main__":unittest.main()
