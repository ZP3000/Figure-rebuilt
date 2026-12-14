"""Automatic source and reproducibility audit, NOT semantic accuracy scoring."""
import argparse,json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skills/figure-rebuilt/scripts"))
from scientific_semantics import associate,verify_source
from document_index import DocumentIndex
from semantic_schema import canonical,digest

def run(paths,output):
    output.mkdir(parents=True,exist_ok=False)
    rows=[];seen=set()
    for p in sorted(set(paths)):
        try:
            i=DocumentIndex(p)
            if i.doi in seen:continue
            seen.add(i.doi)
            r=associate(i);verify_source(i,r)
            if canonical(r)!=canonical(associate(i)):raise ValueError("nondeterministic replay")
            name=digest(i.doi)[:16]+".json"
            (output/name).write_text(json.dumps(r,indent=2,ensure_ascii=False,allow_nan=False))
            n=r["figures"];subs=[s for f in n for s in f["subjects"]]
            row=dict(doi=i.doi,source=p.name,source_sha256=i.sha256,graph_file=name,
                     graph_sha256=digest((output/name).read_bytes()),figures=len(n),
                     labelled_figures=sum(bool(f["expected_labels"]) for f in n),
                     parsed_labelled_figures=sum(bool(f["expected_labels"]) and bool(f["subjects"]) for f in n),
                     labelled_subjects=sum(s["label"]!="figure" for s in subs),
                     subjects_with_property=sum(bool(s["properties"]) for s in subs),
                     subjects_with_specimen_mentions=sum(bool(s["specimen_mentions"]) for s in subs),
                     specimen_codes=r["specimen_registry_count"],ambiguous_codes=r["specimen_registry_ambiguous"],
                     skipped_figures=len(r["skipped_figures"]),skipped_mixture_tables=len(r["skipped_mixture_tables"]),
                     nodes=len(r["nodes"]),edges=len(r["edges"]),sources=len(r["sources"]),
                     source_verified=True,deterministic=True)
        except Exception as e:
            row=dict(source=p.name,error=type(e).__name__+": "+str(e),source_verified=False,deterministic=False)
        rows.append(row)
        print(json.dumps(row,ensure_ascii=False),flush=True)
    ok=[v for v in rows if v["source_verified"]]
    keys=["figures","labelled_figures","parsed_labelled_figures","labelled_subjects","subjects_with_property",
          "subjects_with_specimen_mentions","specimen_codes","ambiguous_codes","skipped_figures",
          "skipped_mixture_tables","nodes","edges","sources"]
    report=dict(mode="source_integrity_and_determinism_only",independent_semantic_accuracy_test=False,
                documents=len(ok),errors=len(rows)-len(ok),**{k:sum(v[k] for v in ok) for k in keys},rows=rows)
    (output/"audit.json").write_text(json.dumps(report,indent=2,ensure_ascii=False))
    print(json.dumps({k:v for k,v in report.items() if k!="rows"},indent=2))
    return report
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("sources",type=Path,nargs="+");p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();r=run(a.sources,a.output);sys.exit(bool(r["errors"]))
