"""Run the integrated V0.3 review pipeline on existing source-linked assets.

Only input manifests and source documents are read. No gold or supplied
labels. Results are structural diagnostics, not scientific accuracy metrics.
"""
import argparse,json,sys,os,time,hashlib
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"skills/figure-rebuilt/scripts"))
from document_index import DocumentIndex
from semantic_schema import canonical,digest
from v03_pipeline import run_figure,validate_report,verify_report

def job(args):
    f,root,output=args
    start=time.monotonic()
    try:
        number=f["id"].rsplit("/Fig",1)[1].upper()
        index=DocumentIndex(root/"sources"/(f["pmc"]+".html"),f["doi"])
        if f.get("source_html_sha256") and index.sha256!=f["source_html_sha256"]:raise ValueError("source manifest hash mismatch")
        r=run_figure(index,number,root/f["image"],f["source_url"],f["image_sha256"])
        verify_report(index,root/f["image"],r)
        path=output/(digest(f["id"])[:16]+".json")
        path.write_text(json.dumps(r,indent=2,ensure_ascii=False,allow_nan=False))
        ps=r["panels"];ms=[p["measurement"] for p in ps if "measurement" in p]
        ls=[l for p in ps for l in p.get("legend_associations",[])]
        ss=[s for p in ps for s in p.get("series_candidates",[])]
        row=dict(id=f["id"],name=f["name"],file=path.name,sha256=digest(path.read_bytes()),image_sha256=r["image_sha256"],
                 source_sha256=r["source_sha256"],expected_labels=len(r["geometry"]["expected_labels"]),
                 labels=len(r["geometry"]["labels"]),panels=len(ps),subject_matches=len(ms),
                 axis_evidence=sum(len(p.get("axis_evidence_ids",[])) for p in ps),
                 measurement_corroborated=sum(m["status"]=="corroborated_candidate" for m in ms),
                 measurement_conflicts=sum(bool(m["conflicts"]) for m in ms),
                 legend_entries=len(ls),style_supported=sum("unresolved_series_style" not in l["conflicts"] for l in ls),
                 legend_corroborated=sum(l["status"]=="corroborated_candidate" for l in ls),
                 legend_specimen_mentions=sum(l["specimen_id"] is not None for l in ls),
                 x_band_specimen_candidates=sum(len(p.get("x_band_specimen_candidates",[])) for p in ps),
                 shared_regions=len(r["shared_region_evidence"]),
                 shared_legend_entries=sum(len(b.get("legend_candidates",[])) for b in r["shared_region_evidence"]),
                 slanted_category_candidates=sum(len(p.get("slanted_category_candidates",[])) for p in ps),
                 shared_texture_memberships=sum(len(p.get("shared_texture_memberships",[])) for p in ps),
                 local_grid_entries=sum(e.get("detection_method")=="aligned_horizontal_stroke_grid" for p in ps for e in p.get("plot",{}).get("legend_entries",[])),
                 competing_legend_entries=sum(bool(e.get("competing_grid_readings") or e.get("text_conflict")) for p in ps for e in p.get("plot",{}).get("legend_entries",[])),
                 marker_shape_support=sum(s.get("style_support") is not None and s["style_support"].get("role")=="isolated_marker_shape_candidate" for s in ss),
                 neutral_style_support=sum(s.get("style_support") is not None and s["style_support"].get("role")=="unique_neutral_stroke_candidate_not_curve_trace" for s in ss),
                 series_candidates=len(ss),series_with_style_support=sum(s["style_support"] is not None for s in ss),
                 series_with_specimen=sum(s["specimen_id"] is not None for s in ss),
                 series_with_condition=sum(s["condition_candidate"] is not None or s["variable_condition"] is not None or s["variant_conditions"] is not None for s in ss),
                 complete_series_candidates=sum(s["complete_candidate"] for s in ss),
                 explicit_variant_links=sum(bool(s["variant_edge_ids"]) for s in ss),
                 category_memberships=sum(len(p.get("category_memberships",[])) for p in ps),
                 visual_evidence=len(r["visual_evidence"]),warnings=r["warnings"],valid=True)
    except Exception as e:
        row=dict(id=f["id"],name=f["name"],valid=False,error=type(e).__name__+": "+str(e))
    row["seconds"]=round(time.monotonic()-start,3)
    return row

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("corpora",type=Path,nargs="+")
    p.add_argument("--output",type=Path,required=True);p.add_argument("--workers",type=int,default=3)
    p.add_argument("--only",action="append",default=[])
    a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=False)
    args=[];seen=set()
    for root in a.corpora:
        for f in json.loads((root/"inputs.json").read_text())["figures"]:
            if a.only and f["name"] not in a.only:continue
            if f["id"] in seen:raise ValueError("duplicate figure")
            seen.add(f["id"]);args.append((f,root,a.output))
    rows=[]
    with ProcessPoolExecutor(max_workers=a.workers) as ex:
        for r in ex.map(job,args):
            rows.append(r);print(json.dumps(r,ensure_ascii=False),flush=True)
    ok=[r for r in rows if r["valid"]]
    keys=["expected_labels","labels","panels","subject_matches","axis_evidence","measurement_corroborated",
          "measurement_conflicts","legend_entries","style_supported","legend_corroborated","legend_specimen_mentions","x_band_specimen_candidates","shared_regions","shared_legend_entries","slanted_category_candidates","shared_texture_memberships","local_grid_entries","competing_legend_entries","marker_shape_support","neutral_style_support","series_candidates","series_with_style_support","series_with_specimen","series_with_condition","complete_series_candidates","explicit_variant_links","category_memberships","visual_evidence"]
    report=dict(mode="unassisted_integrated_development_audit",scientific_accuracy_validated=False,
                strict_v03_accepted=False,figures=len(rows),valid=len(ok),errors=len(rows)-len(ok),
                figures_with_geometric_priority=sum(r["panels"]>0 for r in ok),
                **{k:sum(r[k] for r in ok) for k in keys},rows=rows)
    (a.output/"audit.json").write_text(json.dumps(report,indent=2,ensure_ascii=False))
    print(json.dumps({k:v for k,v in report.items() if k!="rows"},indent=2))
if __name__=="__main__":main()
