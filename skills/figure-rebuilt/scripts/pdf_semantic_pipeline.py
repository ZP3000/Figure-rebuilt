"""Run V0.3 semantic reconstruction candidates from one local PDF only."""
from __future__ import annotations
import argparse,io,json
from pathlib import Path
from pdf_document import PDFDocument
from v03_pipeline import run_prepared,validate_report,VisualEvidence
from semantic_schema import digest,canonical
from scientific_semantics import verify_source

def png_bytes(im):
    b=io.BytesIO();im.save(b,format="PNG");return b.getvalue()

def binding_for(index,number,native):
    return dict(status="pdf_caption_geometry_candidate",source_sha256=index.sha256,
                figure_id=number,page=native["page"],bbox_pt=native["bbox_pt"],dpi=native["dpi"],
                caption_locator=native["caption_locator"])

def run_pdf_figure(index,number,output,dpi=216):
    im,native=index.render(number,dpi);raw=png_bytes(im);sha=digest(raw)
    binding=binding_for(index,number,native)
    result=run_prepared(index,number,im,sha,binding,native)
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    (output/"figure.png").write_bytes(raw)
    (output/"report.json").write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
    return result

def verify_pdf_figure(index,output):
    output=Path(output)
    r=json.loads((output/"report.json").read_text())
    validate_report(r);verify_source(index,r["text_graph"])
    n=r["figure_id"];im,native=index.render(n,r["native_pdf_evidence"]["dpi"])
    if binding_for(index,n,native)!=r["asset_binding"] or canonical(native)!=canonical(r["native_pdf_evidence"]):
        raise ValueError("native PDF evidence changed")
    raw=png_bytes(im)
    if digest(raw)!=r["image_sha256"] or raw!=(output/"figure.png").read_bytes():raise ValueError("rendered PDF crop changed")
    ev=VisualEvidence(im,r["image_sha256"],n)
    ev.rows={row["id"]:row for row in r["visual_evidence"]}
    ev.verify()
    return True

def run_article(path,output,doi=None,dpi=216,figures=None):
    index=PDFDocument(path,doi)
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    # No reference annotations or user crop boxes. Persist missing and
    # competing caption/geometry candidates separately.
    rows=[]
    for n in sorted(index.figures,key=lambda s:(s.startswith("S"),int(s.lstrip("S")))):
        if figures is not None and n not in figures:continue
        try:
            r=run_pdf_figure(index,n,output/("Fig"+n),dpi)
            verify_pdf_figure(index,output/("Fig"+n))
            series=[s for p in r["panels"] for s in p.get("series_candidates",[])]
            rows.append(dict(figure=n,valid=True,panels=len(r["panels"]),series=len(series),
                 complete_series_candidates=sum(s["complete_candidate"] for s in series),
                 specimen_links=sum(s["specimen_id"] is not None for s in series),
                 native_legend_candidates=sum(any(o.get("source")=="native_pdf_word_projection" for o in e.get("local_text_observations",[])) for p in r["panels"] for e in p.get("plot",{}).get("legend_entries",[])),
                 shared_legend_entries=sum(len(b.get("legend_candidates",[])) for b in r["shared_region_evidence"]),
                 shared_texture_memberships=sum(len(p.get("shared_texture_memberships",[])) for p in r["panels"]),
                 condition_links=sum(s["condition_candidate"] is not None or s.get("variable_condition") is not None for s in series),
                 measurement_candidates=sum(p.get("measurement",{}).get("status")=="corroborated_candidate" for p in r["panels"]),
                 image_sha256=r["image_sha256"],report_sha256=digest((output/("Fig"+n)/"report.json").read_bytes())))
        except Exception as e:
            rows.append(dict(figure=n,valid=False,error=type(e).__name__+": "+str(e)))
    if figures is not None:
        for n in sorted(figures-index.figures.keys()):
            rows.append(dict(figure=n,valid=False,error="no_unique_pdf_caption_crop_candidate"))
    result=dict(mode="pdf_only_candidate_pipeline",doi=index.doi,source_sha256=index.sha256,pages=index.pages,
                figures_indexed=len(index.figures),skipped_figures=index.skipped_figures,unpaired_caption_candidates=index.unpaired_caption_candidates,
                skipped_pdf_tables=index.skipped_pdf_tables,table_candidates=len(index.tables),rows=rows,
                scientific_accuracy_validated=False,downstream_eligible=False,numeric_data_extracted=False)
    (output/"audit.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("pdf",type=Path);p.add_argument("--output",type=Path,required=True)
    p.add_argument("--doi");p.add_argument("--dpi",type=int,default=216);p.add_argument("--figure",action="append")
    a=p.parse_args()
    r=run_article(a.pdf,a.output,a.doi,a.dpi,set(a.figure) if a.figure else None)
    print(json.dumps({k:v for k,v in r.items() if k not in ("skipped_figures","skipped_pdf_tables")},ensure_ascii=False,indent=2))
if __name__=="__main__":main()
