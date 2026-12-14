"""Batch PDF-only development audit. No gold labels or externally supplied crops."""
import argparse,json,sys
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skills/figure-rebuilt/scripts"))
from pdf_semantic_pipeline import run_article,verify_pdf_figure
from pdf_document import PDFDocument

def job(v):
    p,o=v
    try:
        r=run_article(p,o)
        i=PDFDocument(p)
        for a in r["rows"]:
            if a["valid"]:verify_pdf_figure(i,o/("Fig"+a["figure"]))
        return dict(file=p.name,doi=r["doi"],source_sha256=r["source_sha256"],pages=r["pages"],
            indexed=r["figures_indexed"],tables=r["table_candidates"],skipped=len(r["skipped_figures"]),
            unpaired_candidates=len(r["unpaired_caption_candidates"]),valid=sum(x["valid"] for x in r["rows"]),
            errors=[x for x in r["rows"] if not x["valid"]],panels=sum(x.get("panels",0) for x in r["rows"]),
            series=sum(x.get("series",0) for x in r["rows"]),complete=sum(x.get("complete_series_candidates",0) for x in r["rows"]),
            specimen_links=sum(x.get("specimen_links",0) for x in r["rows"]),
            condition_links=sum(x.get("condition_links",0) for x in r["rows"]),fresh_source_verified=True)
    except Exception as e:return dict(file=p.name,error=repr(e))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("pdfs",nargs="+",type=Path);p.add_argument("--output",type=Path,required=True)
    p.add_argument("--workers",type=int,default=4)
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
    if len({p.stem for p in a.pdfs})!=len(a.pdfs):raise ValueError("duplicate PDF output names")
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        out=list(pool.map(job,[(p,a.output/p.stem) for p in a.pdfs]))
    (a.output/"pdf-summary.json").write_text(json.dumps(out,indent=2))
    print(json.dumps(out,indent=2))
    return int(any("error" in r or r["errors"] for r in out))
if __name__=="__main__":sys.exit(main())
