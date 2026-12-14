"""Conservative series identities. No calibration or extraction of data values."""
from __future__ import annotations
import re
import cv2
import numpy as np
from semantic_schema import identity
from plot_semantics import style_mask
from condition_parser import observations
from panel_geometry import contains

DURATION=re.compile(r"\d+(?:\.\d+)?\s*[- ]?\s*(?:d|days?|h|hours?)",re.I)
AGE_CONTEXT=re.compile(r"\b(?:curing|hydration|curing age|curing time|hydration age|hydration time)\b",re.I)
OTHER_TIME=re.compile(r"\b(?:exposure|immersion|carbonation|test duration|cycles?|dry.wet|freeze.thaw)\b",re.I)

def duration(s):
    # Preserve original literal; normalization only in explicit time units.
    if not DURATION.fullmatch(s.strip()):return None
    m=re.fullmatch(r"(\d+(?:\.\d+)?)\s*[- ]?\s*(d|days?|h|hours?)",s.strip(),re.I)
    return dict(literal=s,hours=float(m[1])*(24 if m[2].lower().startswith("d") else 1))

def style_support(image,plot,entry):
    """Return separated connected pieces, not a numerical trace.
    Reject diffuse annotation-like marks and color collisions.
    """
    if not entry.get("series_style_evidence"):return None
    if entry["series_style_evidence"].get("role")=="isolated_marker_shape_candidate":
        from marker_style import marker_support
        if len(plot["frame_candidates"])!=1:return None
        return marker_support(image,plot["frame_candidates"][0]["bbox_px"],entry,plot["legend_entries"],plot.get("interior_text",[]))
    if entry["swatch"]["style"]["kind"]=="neutral":
        from legend_grid import neutral_support
        if len(plot["frame_candidates"])!=1:return None
        return neutral_support(image,plot["frame_candidates"][0]["bbox_px"],entry,plot["legend_entries"],plot.get("interior_text",[]))
    if entry["swatch"]["style"]["kind"]!="hue":return None
    if len(plot["frame_candidates"])!=1:return None
    x,y,z,t=plot["frame_candidates"][0]["bbox_px"];w,h=z-x,t-y
    rgb=np.asarray(image.convert("RGB"))
    mask=style_mask(rgb,entry["swatch"]["style"])
    keep=np.zeros(mask.shape,bool)
    dx=max(3,round(.035*w));dy=max(3,round(.035*h))
    keep[y+dy:t-dy,x+dx:z-dx]=True
    for line in plot.get("interior_text",[]):
        a,b,c,d=line["bbox_px"];keep[max(0,b-2):d+2,max(0,a-2):c+2]=False
    for v in plot["legend_entries"]:
        a,b,c,d=v["entry_bbox_px"];keep[max(0,b-2):d+2,max(0,a-2):c+2]=False
    mask&=keep
    _,_,stats,_=cv2.connectedComponentsWithStats(mask.astype("uint8"),8)
    parts=[]
    for a,b,c,d,n in stats[1:]:
        if n>=5:
            parts.append(dict(bbox_px=[int(a),int(b),int(a+c),int(b+d)],pixel_count=int(n)))
    if not parts or len(parts)>500:return None
    bbox=[min(p["bbox_px"][0] for p in parts),min(p["bbox_px"][1] for p in parts),
          max(p["bbox_px"][2] for p in parts),max(p["bbox_px"][3] for p in parts)]
    # One long stroke or repeated detached marks with horizontal spread.
    long=any(p["bbox_px"][2]-p["bbox_px"][0]>=.12*w for p in parts)
    spread=bbox[2]-bbox[0]>=.12*w
    if not (long or len(parts)>=3 and spread):return None
    return dict(bbox_px=bbox,components=parts,style=entry["swatch"]["style"],
                role="color_group_support_not_curve_trace")

def roster(graph):
    return {n["code"]:n["id"] for n in graph["nodes"] if n["kind"]=="Specimen"}

def canonical_code(s):
    """Only typography equivalence: no case folding, digit correction or fuzzy match."""
    s=s.strip().translate(str.maketrans({"‐":"-","‑":"-","–":"-","−":"-"}))
    return re.sub(r"\s*-\s*","-",s)

def code_match(s,codes):
    """Formatting-only match, reject competing canonical spellings."""
    k=canonical_code(s)
    if not k:return None
    hits=[c for c in codes if canonical_code(c)==k]
    if len(hits)!=1:return None
    return hits[0]

def explicit_id(s,codes):
    # Match the full label, or explicit two-field forms only.
    match=code_match(s,codes)
    if match is not None:return match,None
    normalized=canonical_code(s)
    for code in sorted(codes,key=lambda q:(-len(q),q)):
        k=canonical_code(code)
        if not normalized.startswith(k) or code_match(k,codes)!=code:continue
        tail=normalized[len(k):]
        m=re.fullmatch(r"\s*[,;:/]\s*(.+)",tail) or re.fullmatch(r"\s*\(\s*(.+?)\s*\)",tail)
        if m and (d:=duration(m[1])):return code,d
    return None,duration(s)

def recipe_links(graph,sid):
    edges=graph["edges"];nodes={n["id"]:n for n in graph["nodes"]}
    recipe=[e for e in edges if e["source"]==sid and e["kind"]=="defined_in_table"] if sid else []
    variants=[e for e in edges if e["source"]==sid and e["kind"]=="defined_as_variant"] if sid else []
    base=[];links=[];attrs=None
    if len(variants)==1 and variants[0]["status"]=="explicit_candidate":
        v=variants[0];links=[v]
        target=nodes[v["target"]]
        joins=[e for e in edges if e["source"]==target["id"] and e["kind"]=="variant_base_specimen" and e["status"]=="explicit_candidate"]
        if len(joins)==1:
            links+=joins
            base=[e for e in edges if e["source"]==joins[0]["target"] and e["kind"]=="defined_in_table"]
            attrs={k:target[k] for k in ("additive_literal","mixing_method_literal","mass_basis","base_specimen_id")}
    usable=bool(len(recipe)==1 and recipe[0]["status"]=="explicit_candidate")
    # Variant definition does not complete the dosage basis.
    return recipe,links,base,attrs,usable

def build_series(image,plot,legends,subject,graph,measurement,ev,panel_id,full_caption,axis_ids=()):
    codes=roster(graph);out=[]
    entries=plot["legend_entries"]
    local={m["code"] for m in subject.get("specimen_mentions",[]) if m["scope"]=="label_clause"}
    # Only explicit curing context: not infer ages from an arbitrary duration.
    scope=subject.get("text","")
    from semantic_caption import parse_caption
    common=parse_caption(full_caption)["common"]["text"]
    context=scope+" "+common
    age_context=bool(AGE_CONTEXT.search(context) and not OTHER_TIME.search(context))
    single_age=None
    ds=subject.get("durations",[])
    if subject.get("duration_role")=="curing_age_candidate" and len(ds)==1 and age_context:
        single_age=dict(literal=ds[0]["literal"],hours=ds[0]["normalized_hours"])
    x_titles=[a["text"] for a in plot.get("axes",[]) if a["axis"]=="x"]
    x_age=any(AGE_CONTEXT.search(x) for x in x_titles)
    # Series-level condition can be an explicitly variable axis, not a
    # fictitious fixed age. No tick values are read.
    variable=None
    for a in plot.get("axes",[]):
        if a["axis"]!="x":continue
        title=a["text"]
        if AGE_CONTEXT.search(title) and re.search(r"\b(?:days?|d|hours?|h)\b",title,re.I):
            value=dict(role="variable_curing_age",literal=title)
        elif re.fullmatch(r"\s*Time\s*\(\s*min\s*\)\s*",title,re.I):
            value=dict(role="variable_time_unspecified_test_context",literal=title)
        else:continue
        if variable is None:variable=value
        elif variable!=value:variable=None;break
    for e,l in zip(entries,legends):
        code,d=explicit_id(e["text"].strip(),codes)
        support=style_support(image,plot,e)
        flags=list(l["conflicts"])
        if code or d:
            flags=[f for f in flags if f!="unresolved_legend_identity"]
        sid=codes.get(code);recipe=[]
        if sid:
            recipe=[v for v in graph["edges"] if v["source"]==sid and v["kind"]=="defined_in_table"]
            if len(recipe)!=1 or recipe[0]["status"]=="review_required":flags.append("ambiguous_recipe")
            if local and code not in local:flags.append("legend_specimen_outside_explicit_caption_scope")
        elif d and len(local)==1:
            # A unique caption specimen is a candidate, not a guarantee.
            code=next(iter(local));sid=codes.get(code)
            recipe=[v for v in graph["edges"] if v["source"]==sid and v["kind"]=="defined_in_table"]
            if len(recipe)!=1 or recipe[0]["status"]=="review_required":flags.append("ambiguous_recipe")
        recipe,variant_links,base_recipe,variant_attrs,recipe_complete=recipe_links(graph,sid)
        if variant_attrs:
            flags=[f for f in flags if f!="ambiguous_recipe"]
            flags.append("variant_dosage_basis_unresolved")
            if len(base_recipe)!=1 or base_recipe[0]["status"]!="explicit_candidate":flags.append("base_recipe_unresolved")
        if d and single_age and d["hours"]!=single_age["hours"]:flags.append("duration_conflict")
        if subject.get("quantity_role")=="relative_candidate" and (d or single_age):flags.append("comparison_duration_not_curing_age")
        condition=d or single_age
        if condition and not age_context:flags.append("duration_role_unresolved")
        if x_age and condition:flags.append("fixed_age_vs_variable_x_age")
        if not support:flags.append("no_separated_style_support")
        if not sid:flags.append("specimen_identity_unresolved")
        if not condition and not variable and not variant_attrs:flags.append("condition_unresolved")
        if variable and variable["role"]=="variable_time_unspecified_test_context":flags.append("variable_time_role_unresolved")
        if variable and d:flags.append("legend_duration_vs_variable_axis_requires_scope")
        if measurement["status"]!="corroborated_candidate":flags.append("measurement_unresolved")
        # Direct caption evidence must support inherited specimen/condition.
        text_ids={m["evidence_id"] for m in subject.get("specimen_mentions",[]) if m["code"]==code}
        for v in graph["edges"]:
            if v["source"]==subject["subject_id"] and v["kind"]=="condition_mentioned":text_ids.update(v["evidence_ids"])
        for edge in recipe+variant_links+base_recipe:text_ids.update(edge["evidence_ids"])
        for edge in graph["edges"]:
            if edge["source"]==subject["subject_id"] and edge["kind"]=="measurement_candidate":
                text_ids.update(edge["evidence_ids"])
        visual=list(l["visual_evidence_ids"])
        # Axis/title provenance is required for the measurement even
        # when the condition is a fixed age instead of a variable axis.
        visual.extend(axis_ids)
        if support:visual.append(ev.add("series_color_components",support["bbox_px"],support))
        r=dict(series_id=identity("series_candidate",panel_id,e["entry_bbox_px"],e["text"]),
               legend_literal=e["text"],specimen_code=code,specimen_id=sid,
               identity_method="literal_or_typographic_equivalence" if code and explicit_id(e["text"].strip(),codes)[0]==code else "explicit_caption_specimen_candidate" if code else "unresolved",
               recipe_edge_ids=[v["id"] for v in recipe],variant_edge_ids=[v["id"] for v in variant_links],
               base_recipe_edge_ids=[v["id"] for v in base_recipe],variant_conditions=variant_attrs,condition_candidate=condition,
               condition_role="curing_age_candidate" if condition and age_context else variable["role"] if variable and not condition else "unresolved",
               variable_x_axis_age=x_age,variable_condition=variable,measurement=measurement["properties"],
               measurement_units=measurement.get("unit_candidates",[]),
               quantity_role=measurement.get("quantity_role","unspecified"),
               data_origin=l["data_origin"] if l["data_origin"]!="unspecified" else measurement.get("data_origin","unspecified"),visual_evidence_ids=visual,
               text_evidence_ids=sorted(text_ids),style_support=support,
               conflicts=sorted(set(flags)),status="review_required",downstream_eligible=False)
        # A complete candidate means literal slots filled, NOT a proven mapping.
        r["complete_candidate"]=not flags
        out.append(r)
    return out

def category_memberships(series,categories,plot,graph,ev):
    """Associate age-coded separated marks to exact sample categories.

    Pixel positions only; no values or axis calibration. A category is
    never guessed from order, missing codes, or unequal series count.
    """
    if len(plot["frame_candidates"])!=1:return []
    x,y,z,t=plot["frame_candidates"][0]["bbox_px"]
    # Exact x-band code occurrences, each with a unique location.
    cats=[]
    for c in categories:
        b=ev.rows[c["visual_evidence_id"]]["bbox_px"]
        cx=(b[0]+b[2])/2
        if not x<=cx<=z or b[1]<t:continue
        cats.append((cx,c))
    cats.sort(key=lambda v:v[0])
    if len(cats)<2 or len({c["specimen_id"] for _,c in cats})!=len(cats):return []
    gaps=[b[0]-a[0] for a,b in zip(cats,cats[1:])]
    if min(gaps)<12 or max(gaps)>1.5*min(gaps):return []
    # Each series must be an explicit time label and have a resolved
    # curing-age role; otherwise membership is not a condition mapping.
    out=[]
    for s in series:
        if not s["condition_candidate"] or s["condition_role"]!="curing_age_candidate" or s["specimen_id"] is not None:continue
        if not s["style_support"]:continue
        if set(s["conflicts"])-{"specimen_identity_unresolved","ambiguous_recipe"}:continue
        parts=s["style_support"]["components"]
        for j,(cx,c) in enumerate(cats):
            left=(cats[j-1][0]+cx)/2 if j else cx-gaps[0]/2
            right=(cx+cats[j+1][0])/2 if j+1<len(cats) else cx+gaps[-1]/2
            qs=[p for p in parts if p["bbox_px"][0]>=left and p["bbox_px"][2]<=right
                and p["bbox_px"][2]-p["bbox_px"][0]>=3 and p["bbox_px"][3]-p["bbox_px"][1]>=3]
            # Ambiguous colored fragments or crossing curves cannot be
            # promoted. Require a compact single mark in the category.
            if len(qs)!=1:continue
            part=qs[0];b=part["bbox_px"];area=(b[2]-b[0])*(b[3]-b[1])
            if part["pixel_count"]/area<.45:continue
            rec=[e for e in graph["edges"] if e["source"]==c["specimen_id"] and e["kind"]=="defined_in_table"]
            if len(rec)!=1 or rec[0]["status"]!="explicit_candidate":continue
            vi=ev.add("series_category_mark",b,part)
            out.append(dict(series_id=s["series_id"],specimen_id=c["specimen_id"],specimen_code=c["literal"],
                            recipe_edge_ids=[rec[0]["id"]],condition_candidate=s["condition_candidate"],
                            visual_evidence_ids=[*s["visual_evidence_ids"],c["visual_evidence_id"],vi],
                            status="review_required",downstream_eligible=False))
    return out
