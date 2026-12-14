"""S0–S3: source-backed scientific association candidates, without digitizing."""
from __future__ import annotations
import argparse,json
from pathlib import Path
from document_index import DocumentIndex
from semantic_schema import EvidenceGraph,validate,digest
from semantic_caption import parse_caption,field_candidates
from specimen_registry import registry,mentions

def associate(index,figure_ids=None):
    g=EvidenceGraph(index.doi,index.raw,index.kind)
    roster,skipped=registry(index,g)
    from specimen_variants import register_variants
    register_variants(index,g,roster)
    summaries=[]
    for n in sorted(index.figures,key=lambda s:(s.startswith("S"),int(s.lstrip("S")))):
        if figure_ids is not None and n not in figure_ids:continue
        f=index.figures[n];cap=f["caption"];loc=f["locator"]
        source=g.source(loc,cap);p=parse_caption(cap)
        fid=g.node("Figure",n,figure_id=n,element_id=f["element_id"])
        g.edge("contains",g.document,fid,[source],reason="native_figure_element")
        notes=[]
        for note in p["notes"]:
            ev=g.source(loc,cap,note["span"])
            nid=g.node("FigureNote",[n,note["span"]],text=note["text"])
            g.edge("shares_scope",fid,nid,[ev],reason="explicit_figure_note_not_panel_scope")
            notes.append(nid)
        refs=[]
        for ref in index.references:
            if ref["figure_id"]!=n:continue
            ev=g.source(ref["locator"],ref["text"])
            link=g.source(ref["link_locator"],ref["reference_text"]) if ref["reference_text"] else ev
            rid=g.node("BodyReference",[n,ref["locator"],ref["link_locator"]],text=ref["text"],reference_text=ref["reference_text"])
            g.edge("references",rid,fid,[ev,link],reason="native_xref_no_panel_or_series_inference")
            refs.append(rid)
        subjects=p["subjects"]
        # Unlabelled figures may have textual measurement observations;
        # malformed labels stay unresolved, not reinterpreted as panels.
        if not p["expected_labels"]:
            subjects={"figure":dict(label=None,marker_span=None,local=p["whole"],group_scopes=[])}
        rows=[]
        for key,sub in subjects.items():
            subject=fid if key=="figure" else g.node("LabelledSubject",[n,key],label=key,
                                                       geometry_status="not_verified",role="caption_label_reference")
            local=sub["local"]
            local_ev=g.source(loc,cap,local["span"]) if local["text"] else source
            if key!="figure":
                mev=g.source(loc,cap,sub["marker_span"])
                g.edge("caption_describes",fid,subject,[mev,local_ev],reason="literal_label_clause_not_verified_geometry")
            common=p["common"] if key!="figure" else dict(text="",observations=[],span=[0,0])
            fields=field_candidates(sub,common)
            def evidence(v):return g.source(loc,cap,v["span"])
            props=fields["properties"];prop_values=sorted({v["value"] for v in props})
            conflicts=fields["conflicts"]
            measurements=[]
            for value in prop_values:
                relevant=[v for v in props if v["value"]==value]
                obs=[*relevant,*fields["role_evidence"],*fields["origin_evidence"]]
                mid=g.node("Measurement",[n,key,value],property=value,
                           quantity_role=fields["quantity_role"],data_origin=fields["data_origin"],
                           unit_status="unspecified" if not fields["unit_candidates"] else "literal_candidate",
                           association_scope="caption_subject",numeric_data_extracted=False)
                measurements.append(mid)
                g.edge("measurement_candidate",subject,mid,[evidence(v) for v in obs],
                       "review_required" if conflicts else "explicit_candidate",
                       ";".join(conflicts) if conflicts else "inherited_caption_scope" if fields["property_inherited"] else "literal_property",
                       rule="caption_property")
                for u in fields["unit_candidates"]:
                    uid=g.node("Unit",u["value"],unit=u["value"])
                    g.edge("unit_candidate",mid,uid,[evidence(u)],"review_required" if conflicts else "explicit_candidate",
                           "literal_adjacent_caption_unit")
            # A duration or temperature is attached to the textual subject,
            # never to a series or to an individual measurement by position.
            conditions=[]
            for typ,values in (("duration",fields["durations"]),("temperature",fields["temperatures"])):
                for v in values:
                    role=fields["duration_role"] if typ=="duration" else "temperature_role_unresolved"
                    ev=evidence(v)
                    attrs={k:v[k] for k in ("value","unit","normalized_hours") if k in v}
                    cid=g.node("Condition",[n,key,typ,v["span"]],condition_type=typ,role=role,**attrs)
                    g.edge("condition_mentioned",subject,cid,[ev], "review_required",
                           "scope_level_condition_not_series_assignment")
                    conditions.append(cid)
            # Link only mentions, not automatic specimen assignments. A
            # common-scope specimen remains a common-scope mention.
            sm=[]
            for scope in [local,*sub["group_scopes"],common]:
                for m in mentions(scope["text"],roster):
                    a=scope["span"][0];span=[a+m["span"][0],a+m["span"][1]]
                    ev=g.source(loc,cap,span);r=roster[m["code"]]
                    target=subject if scope is local or scope in sub["group_scopes"] else fid
                    g.edge("caption_mentions_specimen",target,r["node_id"],[ev],"review_required",
                           "ambiguous_recipe" if r["ambiguous"] else "mention_only_not_series_identity")
                    sm.append(dict(code=m["code"],scope=scope["kind"],ambiguous_recipe=r["ambiguous"],evidence_id=ev))
            rows.append(dict(label=key,subject_id=subject,text=local["text"],properties=prop_values,
                             quantity_role=fields["quantity_role"],data_origin=fields["data_origin"],
                             durations=fields["durations"],duration_role=fields["duration_role"],
                             temperatures=fields["temperatures"],unit_candidates=fields["unit_candidates"],
                             conflicts=conflicts,specimen_mentions=sm,measurement_ids=measurements,condition_ids=conditions,
                             status="review_required"))
        summaries.append(dict(figure_id=n,caption=cap,caption_status=p["compiler_status"],caption_reason=p["reason"],
                              expected_labels=p["expected_labels"],subjects=rows,notes=notes,body_reference_count=len(refs)))
    result=g.export()
    result.update(stage="S0-S3_candidate_association",figures=summaries,specimen_registry_count=len(roster),
                  specimen_registry_ambiguous=sum(r["ambiguous"] for r in roster.values()),
                  skipped_mixture_tables=skipped,skipped_figures=index.skipped_figures,series_identity_status="not_implemented",
                  geometry_status="not_verified",numeric_data_extracted=False)
    validate(result);return result

def verify_source(index,result):
    """Re-extract every stored source from the original DOM and verify bytes."""
    from document_index import text
    validate(result)
    if index.sha256!=result["source_sha256"] or digest(index.path.read_bytes())!=index.sha256:raise ValueError("source file changed")
    if index.doi!=result["doi"]:raise ValueError("DOI mismatch")
    for e in result["sources"]:
        if index.kind=="pdf_native":
            if index.source_text(e["locator"])!=e["container_text"]:raise ValueError("PDF source locator mismatch "+e["id"])
        else:
            els=index.root.xpath(e["locator"]["dom_path"])
            if len(els)!=1 or text(els[0])!=e["container_text"]:raise ValueError("source locator mismatch "+e["id"])
    return True

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path);p.add_argument("--doi");p.add_argument("--figure",action="append")
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if a.source.suffix.lower()==".pdf":
        from pdf_document import PDFDocument
        index=PDFDocument(a.source,a.doi)
    else:index=DocumentIndex(a.source,a.doi)
    ids={n.upper() for n in a.figure} if a.figure else None
    if ids is not None and not ids<=index.figures.keys():raise ValueError("unknown figure")
    r=associate(index,ids);verify_source(index,r)
    with a.output.open("x",encoding="utf-8") as f:json.dump(r,f,ensure_ascii=False,indent=2,allow_nan=False)
if __name__=="__main__":main()
