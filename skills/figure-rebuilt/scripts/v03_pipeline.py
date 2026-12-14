"""Integrated V0.3 review pipeline: document -> figure -> labelled geometry
-> plot evidence -> scientific association. No numerical data reconstruction.

Local image assets must be explicitly linked to the original DOM and hashed.
Source identity is a manifest assertion with DOM corroboration, not remote
authentication of the image bytes. Visual OCR remains candidate evidence.
"""
from __future__ import annotations
import argparse,json,math,re,io
from pathlib import Path
from PIL import Image
from document_index import DocumentIndex
from scientific_semantics import associate,verify_source
from semantic_schema import digest,identity,canonical,normalize_doi
from panel_geometry import contains,box_iou
from panel_engine import analyze
from plot_semantics import inspect_plot,ocr_lines
from condition_parser import observations

PRESSURE={"Pa","kPa","MPa","GPa"}
# A technique name (TG, XRD, SEM) is not a measured physical quantity.
# Require an explicitly recognized quantity with a supported unit dimension.
QUANTITY_UNITS={
    "compressive_strength":PRESSURE|{"percent"},
    "flexural_strength":PRESSURE|{"percent"},
    "tensile_strength":PRESSURE|{"percent"},
    "setting_time":{"min"},
    "fluidity":{"mm"},
    "slump":{"mm"},
    "slump_flow":{"mm"},
    "porosity":{"percent"},
    "mass_change":{"percent"},
}


def bind_asset(index,number,url):
    f=index.figures[number]
    nodes=index.root.xpath(f["locator"]["dom_path"])
    if len(nodes)!=1:raise ValueError("missing caption node")
    tag="figure" if index.kind=="pmc_html" else "fig"
    parents=nodes[0].xpath("ancestor::"+tag+"[1]")
    if len(parents)!=1:raise ValueError("missing source figure element")
    els=parents[0].xpath(".//img" if tag=="figure" else ".//graphic")
    attrs=[]
    for el in els:
        value=el.get("src") if tag=="figure" else el.get("{http://www.w3.org/1999/xlink}href") or el.get("href")
        if value:attrs.append((el,value))
    if len(attrs)!=1:raise ValueError("ambiguous_or_multipart_source_asset")
    el,value=attrs[0]
    if value!=url:raise ValueError("asset URL does not match native figure")
    return dict(locator=index.loc(el),literal_asset_reference=value,figure_locator=index.loc(parents[0]),
                status="manifest_hash_and_native_reference_match")

def check_box(box,size):
    if len(box)!=4 or any(not isinstance(x,int) or isinstance(x,bool) for x in box):raise ValueError("noninteger visual box")
    a,b,c,d=box
    if not(0<=a<c<=size[0] and 0<=b<d<=size[1]):raise ValueError("invalid visual box")
    return box

class VisualEvidence:
    def __init__(self,image,image_sha,figure_id):
        self.im=image.convert("RGB");self.sha=image_sha;self.fig=figure_id;self.rows={}
    def add(self,kind,box,observation):
        check_box(box,self.im.size)
        crop=self.im.crop(box)
        pixel_sha=digest(canonical(list(crop.size)).encode()+b"\0"+crop.tobytes())
        row=dict(kind=kind,figure_id=self.fig,source_image_sha256=self.sha,bbox_px=box,
                 pixel_sha256=pixel_sha,observation=observation,coordinate_frame="source_pixels_top_left",
                 status="review_required")
        key=identity("visual_evidence",row)
        self.rows[key]=dict(id=key,**row)
        return key
    def verify(self):
        for key,row in self.rows.items():
            crop=self.im.crop(check_box(row["bbox_px"],self.im.size))
            if digest(canonical(list(crop.size)).encode()+b"\0"+crop.tobytes())!=row["pixel_sha256"]:
                raise ValueError("visual evidence mismatch")
            if key!=identity("visual_evidence",{k:v for k,v in row.items() if k!="id"}):
                raise ValueError("visual identity mismatch")
        return True

def text_edges(graph,subject,kind):
    return [e for e in graph["edges"] if e["source"]==subject and e["kind"]==kind]

def resolve_measurement(subject,axes):
    """Do not choose between contradictory y-title observations."""
    props=set(subject.get("properties",[]));q=subject.get("quantity_role","unspecified")
    units={v["value"] for v in subject.get("unit_candidates",[])}
    flags=list(subject.get("conflicts",[]))
    yy=[a for a in axes if a["axis"]=="y"]
    ap={p for a in yy for p in a["properties"]}
    au={u for a in yy for u in a["units"]}
    aq={a["quantity_role"] for a in yy if a["quantity_role"]!="unspecified"}
    if len(props)>1 or len(ap)>1:flags.append("multiple_possible_measurements")
    if props and ap and props!=ap:flags.append("axis_caption_property_conflict")
    if len(au)>1 or len(units)>1 or units and au and units!=au:flags.append("axis_caption_unit_conflict")
    if len(aq)>1 or q!="unspecified" and aq and q not in aq:flags.append("axis_caption_quantity_conflict")
    allprop=props|ap;allunits=units|au
    if any(v.endswith("_strength") for v in allprop):
        if q=="relative_candidate" and allunits&PRESSURE:flags.append("relative_strength_pressure_conflict")
        if q=="absolute_candidate" and "percent" in allunits:flags.append("absolute_strength_percent_conflict")
        if allunits-(PRESSURE|{"percent"}):flags.append("strength_dimension_conflict")
    # Only call it corroborated when the same explicit property occurs in
    # both caption and y-axis, with one explicit compatible unit.
    role=q if q!="unspecified" else next(iter(aq)) if len(aq)==1 else "unspecified"
    paired_axis=any(set(a["properties"])==props and set(a["units"])==allunits for a in yy)
    valid_dimension=bool(len(props)==1 and allunits and allunits<=QUANTITY_UNITS.get(next(iter(props)),set()))
    corroborated=bool(len(props)==1 and props==ap and len(allunits)==1 and paired_axis and valid_dimension and not flags)
    return dict(properties=sorted(allprop),unit_candidates=sorted(allunits),quantity_role=role,
                data_origin=subject.get("data_origin","unspecified"),
                status="corroborated_candidate" if corroborated else "review_required",
                conflicts=sorted(set(flags)),reason="matching_caption_and_y_title" if corroborated else "insufficient_or_conflicting_scope",
                numeric_data_extracted=False)

def resolve_legend(entry,subject,graph):
    """Exact legend identity only. A visual style group is not a traced series."""
    value=entry["text"].strip();nodes={n["id"]:n for n in graph["nodes"]}
    codes=[n for n in nodes.values() if n["kind"]=="Specimen" and n["code"]==value]
    local_codes={m["code"] for m in subject.get("specimen_mentions",[]) if m["scope"]=="label_clause"}
    conflicts=[];recipe_edges=[];sid=None
    if len(codes)==1:
        sid=codes[0]["id"]
        recipe_edges=text_edges(graph,sid,"defined_in_table")
        if len(recipe_edges)!=1 or recipe_edges[0]["status"]=="review_required":conflicts.append("ambiguous_recipe")
        if local_codes and value not in local_codes:conflicts.append("legend_specimen_outside_explicit_caption_scope")
    obs=observations(value)
    duration=[o for o in obs if o["kind"]=="duration"]
    # Only an isolated duration label, no assumed hydration/exposure role.
    duration=duration if len(duration)==1 and re.fullmatch(r"\d+(?:\.\d+)?\s*(?:d|days?|h|hours?)",value,re.I) else []
    if duration and sid is not None:conflicts.append("ambiguous_specimen_or_duration")
    if duration and subject.get("quantity_role")=="relative_candidate":conflicts.append("ratio_series_duration_scope_unresolved")
    known_durations={o["normalized_hours"] for o in subject.get("durations",[])}
    if duration and subject.get("duration_role")=="curing_age_candidate" and known_durations and duration[0]["normalized_hours"] not in known_durations:
        conflicts.append("legend_duration_vs_caption")
    pred=any(o["kind"]=="predicted_origin" for o in obs);meas=any(o["kind"]=="measured_origin" for o in obs)
    origin="mixed_or_conflicting" if pred and meas else "predicted_or_derived_candidate" if pred else "measured_candidate" if meas else "unspecified"
    if origin=="mixed_or_conflicting":conflicts.append("legend_origin_conflict")
    caporigin=subject.get("data_origin","unspecified")
    if caporigin in ("measured_candidate","predicted_or_derived_candidate") and origin not in ("unspecified",caporigin):
        conflicts.append("legend_caption_origin_conflict")
    has_style=entry.get("series_style_evidence") is not None
    if not has_style:conflicts.append("unresolved_series_style")
    if entry.get("competing_grid_readings") or entry.get("text_conflict"):conflicts.append("competing_legend_readings")
    if sid is None and not duration and origin=="unspecified":conflicts.append("unresolved_legend_identity")
    return dict(literal=value,specimen_id=sid,recipe_edge_ids=[e["id"] for e in recipe_edges],
                duration_candidates=duration,duration_role="legend_duration_not_verified_curing_age",
                data_origin=origin,status="corroborated_candidate" if not conflicts else "review_required",
                conflicts=sorted(set(conflicts)),association_kind="legend_style_group_not_traced_series")

def run_figure(index,number,path,asset_url,expected_sha):
    path=Path(path);raw=path.read_bytes();sha=digest(raw)
    if sha!=expected_sha:raise ValueError("image manifest hash mismatch")
    binding=bind_asset(index,number,asset_url)
    with Image.open(io.BytesIO(raw)) as src:
        im=src.convert("RGB")
    return run_prepared(index,number,im,sha,binding)

def run_prepared(index,number,im,sha,binding,native=None):
    graph=associate(index,{number});verify_source(index,graph)
    f=graph["figures"][0];cap=f["caption"]
    ev=VisualEvidence(im,sha,number)
    # No caller labels or reference layouts. Use only native caption.
    geometry=analyze(im,cap,label_strategy="appearance-aware",geometry_strategy="anchor",figure_id=number)
    subj={s["label"]:s for s in f["subjects"]}
    panels=[]
    layouts=geometry["layouts"]
    if len(layouts)==1:
        panels=layouts[0]
    elif not f["expected_labels"] and not geometry["expected_labels"] and "figure" in subj:
        # This is a figure-level probe, not an invented labelled panel.
        panels=[dict(label="figure",bbox_px=[0,0,*im.size],association_status="figure_scope_only")]
    results=[];warnings=[]
    if set(f["expected_labels"])!=set(geometry["expected_labels"]):warnings.append("caption_geometry_marker_disagreement")
    if not panels:warnings.append("no_unique_geometric_review_priority")
    if geometry.get("search_truncated",geometry["constraint_solution"]["search_truncated"]):
        warnings.append("geometry_search_incomplete")
    shared=[]
    for region in geometry.get("shared_regions",[]):
        box=check_box(region["bbox_px"],im.size)
        rid=ev.add("shared_region_candidate",box,region)
        words=[ev.add("shared_region_text_ocr",line["bbox_px"],line) for line in ocr_lines(im,box)]
        from shared_legend import band_entries
        band=[]
        for item in band_entries(im,box):
            ids=[ev.add("shared_legend_text",item["text_evidence"]["bbox_px"],item["text_evidence"]),
                 ev.add("shared_legend_swatch_texture",item["swatch_bbox_px"],item["texture"])]
            band.append(dict(item,visual_evidence_ids=ids))
        shared.append(dict(region_evidence_id=rid,text_evidence_ids=words,legend_candidates=band,
                           scope="figure_shared_candidate",ownership="unresolved",status="review_required"))
    for p in panels:
        box=check_box(p["bbox_px"],im.size);label=p["label"]
        panel_ev=ev.add("panel_crop_candidate",box,dict(label=label,association_status=p.get("association_status","candidate")))
        s=subj.get(label)
        if s is None:
            results.append(dict(label=label,panel_evidence_id=panel_ev,status="review_required",reason="no_literal_caption_subject"));continue
        plot=inspect_plot(im,box,native)
        # Preserve all axes and swatches, with exact source pixel evidence.
        axis_ids=[]
        for a in plot["axes"]:
            axis_ids.append(ev.add("axis_title_ocr",a["ocr"]["bbox_px"],a))
        legends=[]
        for entry in plot["legend_entries"]:
            ee=[ev.add("legend_text_ocr",entry["text_evidence"]["bbox_px"],entry["text_evidence"]),
                ev.add("legend_swatch",entry["swatch"]["bbox_px"],entry["swatch"])]
            for obs in entry.get("local_text_observations",[]):
                ee.append(ev.add("legend_local_text_observation",obs["bbox_px"],obs))
            for competing in entry.get("competing_grid_readings",[]):
                for obs in competing.get("local_text_observations",[]):
                    ee.append(ev.add("legend_competing_text_observation",obs["bbox_px"],obs))
            if entry.get("series_style_evidence"):
                ee.append(ev.add("plot_style_support",entry["series_style_evidence"]["bbox_px"],entry["series_style_evidence"]))
            v=resolve_legend(entry,s,graph);v["visual_evidence_ids"]=ee
            legends.append(v)
        categories=[]
        # No numeric tick reading or coordinate-value pairing. Only exact
        # document-local specimen codes observed in the x-axis band.
        for line in plot.get("x_axis_text",[]):
            for word in line["words"]:
                if word["confidence"]<60:continue
                code=word["text"].strip()
                if not re.search(r"[A-Za-z]",code):continue
                candidates=[n for n in graph["nodes"] if n["kind"]=="Specimen" and n["code"]==code]
                if len(candidates)!=1:continue
                sid=candidates[0]["id"];recipes=text_edges(graph,sid,"defined_in_table")
                categories.append(dict(literal=code,specimen_id=sid,recipe_edge_ids=[e["id"] for e in recipes],
                    visual_evidence_id=ev.add("x_band_specimen_ocr",word["bbox_px"],word),
                    status="review_required",reason="exact_text_match_not_verified_category_or_series"))
        # Additional rotated x-band observations are kept separate from
        # category membership until geometry and style are corroborated.
        slanted=[]
        if len(plot["frame_candidates"])==1:
            from shared_legend import slanted_categories
            x,y,z,t=plot["frame_candidates"][0]["bbox_px"]
            codes={n["code"]:n["id"] for n in graph["nodes"] if n["kind"]=="Specimen"}
            if box[3]-t>=8:
                for obs in slanted_categories(im,[x,t,z,box[3]],codes):
                    code=obs["specimen_code"];sid=codes[code]
                    slanted.append(dict(literal=obs["text"],specimen_code=code,specimen_id=sid,
                        recipe_edge_ids=[e["id"] for e in text_edges(graph,sid,"defined_in_table")],
                        visual_evidence_id=ev.add("slanted_x_band_specimen_ocr",obs["bbox_px"],obs),
                        status="review_required",reason="rotated_text_candidate_not_verified_category"))
        m=resolve_measurement(s,plot["axes"])
        # A panel with incomplete or ambiguous plot segmentation cannot be
        # scientifically accepted; all statuses are candidate-level only.
        if warnings:
            m["status"]="review_required"
            m["conflicts"]=sorted(set(m["conflicts"]+warnings))
        if m["conflicts"]:
            for v in legends:
                v["status"]="review_required"
                v["conflicts"]=sorted(set(v["conflicts"]+["measurement_scope_conflict"]))
        from series_semantics import build_series,category_memberships
        series=build_series(im,plot,legends,s,graph,m,ev,panel_ev,cap,axis_ids)
        memberships=category_memberships(series,categories,plot,graph,ev)
        from bar_texture import category_links
        shared_matches=[]
        bands=[b["legend_candidates"] for b in shared if b.get("legend_candidates")]
        if len(bands)==1:
            shared_matches=category_links(im,plot,bands[0],slanted,s,graph,m,ev,axis_ids)
        te=text_edges(graph,s["subject_id"],"measurement_candidate")
        text_ids=sorted({e for t in te for e in t["evidence_ids"]})
        results.append(dict(label=label,subject_id=s["subject_id"],panel_evidence_id=panel_ev,
                            measurement=m,measurement_text_evidence_ids=text_ids,
                            axis_evidence_ids=axis_ids,plot=plot,legend_associations=legends,x_band_specimen_candidates=categories,series_candidates=series,category_memberships=memberships,slanted_category_candidates=slanted,shared_texture_memberships=shared_matches,
                            status="review_required",downstream_eligible=False))
    ev.verify()
    result=dict(schema_version="0.3-alpha2-dev",doi=index.doi,figure_id=number,source_sha256=index.sha256,
                image_sha256=sha,image_size=list(im.size),asset_binding=binding,text_graph=graph,
                geometry=geometry,panels=results,shared_region_evidence=shared,visual_evidence=sorted(ev.rows.values(),key=lambda r:r["id"]),
                warnings=warnings,status="review_required",downstream_eligible=False,numeric_data_extracted=False,
                strict_v03_accepted=False)
    if native is not None:result["native_pdf_evidence"]=native
    validate_report(result)
    return result

def validate_report(r):
    from semantic_schema import validate
    validate(r["text_graph"])
    if r["downstream_eligible"] is not False or r["numeric_data_extracted"] is not False or r["strict_v03_accepted"] is not False:
        raise ValueError("invalid acceptance state")
    if r["doi"]!=r["text_graph"]["doi"] or r["source_sha256"]!=r["text_graph"]["source_sha256"]:
        raise ValueError("document scope mismatch")
    vs={e["id"]:e for e in r["visual_evidence"]};ts={e["id"] for e in r["text_graph"]["sources"]}
    ns={e["id"] for e in r["text_graph"]["nodes"]};es={e["id"] for e in r["text_graph"]["edges"]}
    if len(vs)!=len(r["visual_evidence"]):raise ValueError("duplicate visual evidence")
    for e in vs.values():
        check_box(e["bbox_px"],r["image_size"])
        if e["source_image_sha256"]!=r["image_sha256"] or e["figure_id"]!=r["figure_id"]:raise ValueError("visual source mismatch")
        if e["id"]!=identity("visual_evidence",{k:v for k,v in e.items() if k!="id"}):raise ValueError("visual identity mismatch")
    for region in r.get("shared_region_evidence",[]):
        rid=region["region_evidence_id"]
        if rid not in vs or vs[rid]["kind"]!="shared_region_candidate":raise ValueError("missing shared evidence")
        for id in region["text_evidence_ids"]+[id for v in region.get("legend_candidates",[]) for id in v["visual_evidence_ids"]]:
            if id not in vs or not contains(vs[rid]["bbox_px"],vs[id]["bbox_px"]):raise ValueError("shared OCR outside region")
    for p in r["panels"]:
        if p["panel_evidence_id"] not in vs or vs[p["panel_evidence_id"]]["kind"]!="panel_crop_candidate":raise ValueError("missing panel evidence")
        bounds=vs[p["panel_evidence_id"]]["bbox_px"]
        if not p.get("subject_id"):continue
        if p["subject_id"] not in ns or not set(p["measurement_text_evidence_ids"])<=ts:raise ValueError("unknown text provenance")
        for id in p["axis_evidence_ids"]+[id for l in p["legend_associations"] for id in l["visual_evidence_ids"]]:
            if id not in vs or not contains(bounds,vs[id]["bbox_px"]):raise ValueError("visual evidence outside panel")
        nodes={n["id"]:n for n in r["text_graph"]["nodes"]};edges={e["id"]:e for e in r["text_graph"]["edges"]}
        for v in p.get("series_candidates",[]):
            if v["downstream_eligible"] is not False or v["status"]!="review_required":raise ValueError("series is not review-only")
            if not set(v["text_evidence_ids"])<=ts:raise ValueError("series text evidence missing")
            for id in v["visual_evidence_ids"]:
                if id not in vs or not contains(bounds,vs[id]["bbox_px"]):raise ValueError("series visual evidence outside panel")
            sid=v["specimen_id"]
            if sid is not None and (sid not in nodes or nodes[sid]["kind"]!="Specimen" or nodes[sid]["code"]!=v["specimen_code"]):raise ValueError("series specimen mismatch")
            if any(id not in edges or edges[id]["source"]!=sid or edges[id]["kind"]!="defined_in_table" for id in v["recipe_edge_ids"]):raise ValueError("series recipe mismatch")
            vi=v.get("variant_edge_ids",[]);bi=v.get("base_recipe_edge_ids",[])
            if vi:
                if len(vi)!=2 or any(id not in edges for id in vi):raise ValueError("invalid variant chain")
                first,second=[edges[id] for id in vi]
                if first["source"]!=sid or first["kind"]!="defined_as_variant" or second["source"]!=first["target"] or second["kind"]!="variant_base_specimen":raise ValueError("variant chain mismatch")
                if any(id not in edges or edges[id]["source"]!=second["target"] or edges[id]["kind"]!="defined_in_table" for id in bi):raise ValueError("base recipe mismatch")
            elif bi:raise ValueError("base recipe without variant definition")
        for v in p.get("slanted_category_candidates",[]):
            sid=v["specimen_id"];id=v["visual_evidence_id"]
            if sid not in nodes or nodes[sid].get("code")!=v["specimen_code"]:raise ValueError("slanted specimen mismatch")
            if any(e not in edges or edges[e]["source"]!=sid or edges[e]["kind"]!="defined_in_table" for e in v["recipe_edge_ids"]):raise ValueError("slanted recipe mismatch")
            if id not in vs or not contains(bounds,vs[id]["bbox_px"]):raise ValueError("slanted evidence outside panel")
        shared_ids={id for b in r.get("shared_region_evidence",[]) for q in b.get("legend_candidates",[]) for id in q["visual_evidence_ids"]}
        for v in p.get("shared_texture_memberships",[]):
            if v["status"]!="review_required" or v["downstream_eligible"] is not False:raise ValueError("invalid shared membership status")
            sid=v["specimen_id"]
            if sid not in nodes or nodes[sid].get("code")!=v["specimen_code"]:raise ValueError("shared membership specimen mismatch")
            if any(e not in edges or edges[e]["source"]!=sid or edges[e]["kind"]!="defined_in_table" for e in v["recipe_edge_ids"]):raise ValueError("shared membership recipe mismatch")
            if not set(v["text_evidence_ids"])<=ts or not v["shared_legend_evidence_ids"] or not set(v["shared_legend_evidence_ids"])<=shared_ids:raise ValueError("shared membership evidence mismatch")
            linked=[q for b in r.get("shared_region_evidence",[]) for q in b.get("legend_candidates",[]) if set(q["visual_evidence_ids"])==set(v["shared_legend_evidence_ids"])]
            if len(linked)!=1 or linked[0]["duration"]!=v["condition_candidate"]:raise ValueError("shared duration mismatch")
            for id in v["visual_evidence_ids"]:
                if id not in vs or id not in v["shared_legend_evidence_ids"] and not contains(bounds,vs[id]["bbox_px"]):raise ValueError("shared membership evidence outside panel")
        series_ids={v["series_id"] for v in p.get("series_candidates",[])}
        for m in p.get("category_memberships",[]):
            if m["series_id"] not in series_ids or m["downstream_eligible"] is not False:raise ValueError("invalid category membership")
            if m["specimen_id"] not in nodes or nodes[m["specimen_id"]].get("code")!=m["specimen_code"]:raise ValueError("invalid category specimen")
            if any(id not in edges or edges[id]["source"]!=m["specimen_id"] or edges[id]["kind"]!="defined_in_table" for id in m["recipe_edge_ids"]):raise ValueError("category recipe mismatch")
            if any(id not in vs or not contains(bounds,vs[id]["bbox_px"]) for id in m["visual_evidence_ids"]):raise ValueError("category evidence mismatch")
        for l in p["legend_associations"]+p.get("x_band_specimen_candidates",[]):
            sid=l["specimen_id"]
            if sid is not None and (sid not in nodes or nodes[sid]["kind"]!="Specimen" or nodes[sid]["code"]!=l["literal"]):
                raise ValueError("foreign or mismatched specimen")
            if any(id not in edges or edges[id]["source"]!=sid or edges[id]["kind"]!="defined_in_table" for id in l["recipe_edge_ids"]):
                raise ValueError("unknown or mismatched recipe")
            if "visual_evidence_id" in l:
                id=l["visual_evidence_id"]
                if id not in vs or not contains(bounds,vs[id]["bbox_px"]):raise ValueError("category OCR outside panel")
    canonical(r);return True

def verify_report(index,path,r):
    """Verify persisted provenance against exact local source bytes."""
    validate_report(r)
    verify_source(index,r["text_graph"])
    if bind_asset(index,r["figure_id"],r["asset_binding"]["literal_asset_reference"])!=r["asset_binding"]:
        raise ValueError("asset binding mismatch")
    raw=Path(path).read_bytes()
    if digest(raw)!=r["image_sha256"]:raise ValueError("image changed")
    with Image.open(io.BytesIO(raw)) as im:
        if list(im.size)!=r["image_size"]:raise ValueError("image size changed")
        ev=VisualEvidence(im,r["image_sha256"],r["figure_id"])
        ev.rows={row["id"]:row for row in r["visual_evidence"]}
        return ev.verify()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path);p.add_argument("image",type=Path);p.add_argument("--figure",required=True)
    p.add_argument("--asset-reference",required=True);p.add_argument("--image-sha256",required=True)
    p.add_argument("--doi");p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();i=DocumentIndex(a.source,a.doi)
    r=run_figure(i,a.figure.upper(),a.image,a.asset_reference,a.image_sha256)
    with a.output.open("x",encoding="utf-8") as f:json.dump(r,f,ensure_ascii=False,indent=2,allow_nan=False)

if __name__=="__main__":main()
