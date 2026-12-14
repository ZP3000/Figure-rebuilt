"""Conservative caption scoping using the existing source-spanned compiler.

A label denotes a textual subject, not proof of a separate graphic panel.
Unknown or malformed grammar never invents a marker-to-clause mapping.
"""
from __future__ import annotations
import re
from caption_compiler import compile_caption,MARK,HEAD,trim
from condition_parser import observations

# These are explicit document-level note introducers, not arbitrary full stops.
TAIL=re.compile(r"(?:(?<=\.)|(?<=;))\s*(?:Note\s*:|Notes\s*:|Symbols\s*:|The (?:three|four|five|six|seven|eight|nine|ten|\d+) subplots\b)",re.I)
DIAGNOSTIC=re.compile(r"\b(?:residual|predicted values and actual values|actual and predicted values|response surface|contour plots?|fitting)\b",re.I)
LEADING_HEAD=re.compile(r"^\s*Fig(?:ure)?\.?\s*[Ss]?\d+\s*[.:]?\s*",re.I)

def make_scope(s,span,kind):
    a,b=span
    if not 0<=a<=b<=len(s):raise ValueError("caption span out of bounds")
    literal=s[a:b]
    obs=[]
    for v in observations(literal):
        q=dict(v,span=[a+v["span"][0],a+v["span"][1]])
        obs.append(q)
    return dict(kind=kind,span=[a,b],text=literal,observations=obs)

def parse_caption(s):
    # Remove *only* explicitly identified trailing notes from the parse input.
    # All offsets remain in the original normalized caption.
    tail=TAIL.search(s)
    cut=tail.start() if tail else len(s)
    core=s[:cut]
    p=compile_caption(core)
    notes=[make_scope(s,[cut,len(s)],"figure_note")] if tail else []
    # The old parser is strict on delimiter words. Recover the narrow
    # grammar '... for (a) X, and (b) Y' with no implicit reading order.
    if p["status"]!="explicit_clause_candidates":
        marks=list(MARK.finditer(core))
        names=[m[1].lower() for m in marks]
        # Only permit simple unambiguous prefixes, no nested marker groups,
        # and delimiters with no other trailing marker-like text.
        if (len(marks)>=2 and len(set(names))==len(names) and
            core.count("(")==core.count(")") and
            re.search(r"\bfor\s*$",core[:marks[0].start()],re.I)):
            clauses={}
            for i,m in enumerate(marks):
                end=marks[i+1].start() if i+1<len(marks) else len(core)
                raw=core[m.end():end]
                if i+1<len(marks) and not re.search(r"(?:[,;]|\band)\s*$",raw,re.I):
                    clauses={};break
                a,b=trim(core,m.end(),end)
                if i+1<len(marks):
                    q=re.search(r"\s+and\s*$",core[a:b],re.I)
                    if q:b=a+q.start();a,b=trim(core,a,b)
                if not core[a:b]:clauses={};break
                clauses[names[i]]=dict(text=core[a:b],clause_span=[a,b],marker_span=list(m.span()),association_kind="explicit_literal")
            if len(clauses)==len(marks):
                p.update(status="explicit_clause_candidates",grammar="semantic_for_prefix",
                         common_prefix=core[:marks[0].start()],clauses=clauses)
                p.pop("reason",None)
    if p["status"]!="explicit_clause_candidates":
        marks=list(MARK.finditer(core));names=[m[1].lower() for m in marks]
        if (len(marks)>=2 and len(set(names))==len(names) and
            core.count("(")==core.count(")")==len(marks) and
            core[:marks[0].start()].rstrip().endswith(":")):
            clauses={}
            for i,m in enumerate(marks):
                a,b=trim(core,m.end(),marks[i+1].start() if i+1<len(marks) else len(core))
                if not re.fullmatch(r"\d+(?:\.\d+)?\s*(?:d|days?|h|hours?)\.?",core[a:b],re.I):
                    clauses={};break
                clauses[names[i]]=dict(text=core[a:b],clause_span=[a,b],marker_span=list(m.span()),association_kind="explicit_literal")
            if len(clauses)==len(marks):
                p.update(status="explicit_clause_candidates",grammar="semantic_duration_clauses",
                         common_prefix=core[:marks[0].start()],clauses=clauses)
                p.pop("reason",None)
    common_text=p.get("common_prefix","")
    # Some legacy suffix parses carry no common prefix. Do not infer one.
    if common_text and not core.startswith(common_text):
        raise ValueError("compiler prefix mismatch")
    common=make_scope(s,[0,len(common_text)],"shared_intro")
    subjects={}
    if p["status"]=="explicit_clause_candidates":
        for label,c in p["clauses"].items():
            a,b=c["clause_span"]
            if s[a:b]!=c["text"]:
                # Legacy suffix parser trims surrounding whitespace in its
                # string but not its span. Repair only literal whitespace.
                x,y=trim(s,a,b," \t\n\r")
                if s[x:y]!=c["text"]:
                    return dict(caption=s,compiler_status="review_required",grammar=p.get("grammar"),
                                reason="compiler_literal_mismatch",expected_labels=p.get("expected_labels",[]),
                                common=common,notes=notes,subjects={},whole=make_scope(s,[0,cut],"figure_description"))
                a,b=x,y
            local=make_scope(s,[a,b],"label_clause")
            scopes=[]
            # The respectively compiler supplies a literal shared_scope;
            # bind it only to the AST group's unique original substring.
            if c.get("shared_scope"):
                for v in p["ast"]:
                    if v["kind"]!="respectively_group" or label not in v.get("labels",[]):continue
                    matches=list(re.finditer(re.escape(c["shared_scope"]),s[v["span"][0]:v["span"][1]]))
                    if len(matches)==1:
                        m=matches[0];offset=v["span"][0]
                        scopes.append(make_scope(s,[offset+m.start(),offset+m.end()],"respectively_scope"))
            subjects[label]=dict(label=label,marker_span=c["marker_span"],local=local,group_scopes=scopes)
    # For an unlabelled figure, retain figure-level observations only. A
    # malformed marker grammar is not equivalent to an unlabelled figure.
    whole=make_scope(s,[0,cut],"figure_description")
    return dict(caption=s,compiler_status=p["status"],grammar=p.get("grammar"),
                reason=p.get("reason"),expected_labels=p.get("expected_labels",[]),
                common=common,notes=notes,subjects=subjects,whole=whole)

def field_candidates(subject,common):
    """Resolve only explicit textual properties and condition observations.

    Output scope-level candidates, not values belonging to a data series.
    The common introduction is context, not proof that all its attributes
    apply to every label. Preserve conflicting observations as review.
    """
    local=subject["local"]["observations"]
    group=[o for s in subject["group_scopes"] for o in s["observations"]]
    shared=common["observations"]+group
    def by(xs,k):return [v for v in xs if v["kind"]==k]
    def unique(xs):return {str(x["value"]) for x in xs}
    props=by(local,"property")
    if not props and re.search(r"\bstrength\b",common["text"],re.I):
        props=by(local,"property_shorthand")
    inherited=False
    if not props:
        choices=by(shared,"property")
        # Unknown paired modality in "XRD and ..." is not an implicit
        # declaration that the recognized XRD belongs to every subject.
        coordinated=bool(re.search(r"\b(?:and|or)\b",common["text"],re.I) and
                         len(unique(choices))==1 and re.fullmatch(r"[a-z][a-z -]+[.]?",subject["local"]["text"].strip(),re.I)
                         and not re.search(r"\b(?:setting|curing|hydration|age)\b",subject["local"]["text"],re.I))
        # Generic workability is not the same quantity as an individual
        # test, and model residuals are not measured strength.
        if len(unique(choices))==1 and not coordinated and not DIAGNOSTIC.search(subject["local"]["text"]):
            props=choices;inherited=True
    role_obs=by(local+shared,"relative_quantity")
    # A ratio of a predictor (e.g. GGBS/FA mass ratio) is not a
    # normalized response (compressive strength). Require family agreement.
    families={"compressive_strength":"strength","flexural_strength":"strength","tensile_strength":"strength",
              "mass_change":"mass","density":"density","porosity":"porosity",
              "thermal_conductivity":"thermal conductivity","fluidity":"fluidity"}
    tokens={families[v["value"]] for v in props if v["value"] in families}
    role_obs=[v for v in role_obs if any(re.search(r"\b"+re.escape(q)+r"\b",v["literal"],re.I) for q in tokens)]
    origin_pred=by(local+shared,"predicted_origin")
    origin_meas=by(local+shared,"measured_origin")
    # Relative/ratio and predicted/experimental are independent axes.
    quantity="relative_candidate" if role_obs else "unspecified"
    origin=("mixed_or_conflicting" if origin_pred and origin_meas else
            "predicted_or_derived_candidate" if origin_pred else
            "measured_candidate" if origin_meas else "unspecified")
    diagnostic=bool(DIAGNOSTIC.search(subject["local"]["text"]) or DIAGNOSTIC.search(common["text"]))
    local_units=by(local,"unit")
    # Percent in a composition is not a strength unit. Bind units only
    # when adjacent to an explicit property, e.g. compressive strength (MPa).
    attached=[]
    for u in local_units:
        for p in by(local,"property"):
            gap=subject["local"]["text"][p["span"][1]-subject["local"]["span"][0]:u["span"][0]-subject["local"]["span"][0]]
            if u["span"][0]>=p["span"][1] and re.fullmatch(r"[\s(,:]*",gap):attached.append(u)
    if any(u["value"]=="percent" for u in attached) and any(p["value"].endswith("_strength") for p in props):
        quantity="relative_candidate"
    conflicts=[]
    pressure={"Pa","kPa","MPa","GPa"}
    if quantity=="unspecified" and len(unique(props))==1 and any(p["value"].endswith("_strength") for p in props) and any(u["value"] in pressure for u in attached):
        quantity="absolute_candidate"
    if len(unique(props))>1:conflicts.append("multiple_properties")
    if len(unique(attached))>1:conflicts.append("multiple_adjacent_units")
    if any(p["value"].endswith("_strength") for p in props) and any(u["value"] not in pressure|{"percent"} for u in attached):
        conflicts.append("strength_unit_dimension_conflict")
    if quantity=="relative_candidate" and any(u["value"] in {"Pa","kPa","MPa","GPa"} for u in attached):conflicts.append("relative_vs_pressure_unit")
    if origin=="mixed_or_conflicting":conflicts.append("mixed_data_origin")
    if diagnostic:conflicts.append("diagnostic_or_model_plot")
    durations=by(local,"duration")
    inherited_duration=False
    duration_context=subject["local"]["text"]+" "+common["text"]+" "+" ".join(s["text"] for s in subject["group_scopes"])
    if not durations and not role_obs:
        cand=by(shared,"duration")
        # Inherit only a single explicit curing-age statement, not a
        # duration from test/exposure or a list of ages.
        ctx=common["text"]+" "+" ".join(s["text"] for s in subject["group_scopes"])
        if len(cand)==1 and re.search(r"\b(?:cur(?:e[ds]?|ing)|hydrat(?:ed|ion))\b",ctx,re.I):
            durations=cand;inherited_duration=True
    temperatures=by(local,"temperature")
    if not temperatures:
        cand=by(shared,"temperature")
        if len(cand)==1 and re.search(r"\b(?:cured|curing|heated|treated|exposed)\b",common["text"],re.I):
            temperatures=cand
    if role_obs:
        duration_role="comparison_or_ratio_duration"
    elif re.search(r"\b(?:exposure|exposed|immersion|carbonation|testing|test duration)\b",duration_context,re.I):
        duration_role="duration_role_unresolved"
    elif re.search(r"\b(?:cur(?:e[ds]?|ing)|hydrat(?:ed|ion)|ages?)\b",duration_context,re.I):
        duration_role="curing_age_candidate"
    else:duration_role="duration_role_unresolved"
    return dict(properties=props,property_inherited=inherited,quantity_role=quantity,
                data_origin=origin,role_evidence=role_obs,origin_evidence=origin_pred+origin_meas,
                unit_candidates=attached,durations=durations,duration_inherited=inherited_duration,
                temperatures=temperatures,duration_role=duration_role,conflicts=conflicts)
