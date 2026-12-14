"""Caption syntax compiler: source spans, group scopes, conservative assignments."""
import re
MARK=re.compile(r"\(([a-z])\)",re.I)
HEADER=re.compile(r"^\s*Fig(?:ure)?\.?\s*[Ss]?\d+\s*[.:]?\s*",re.I)
GROUP=re.compile(r"\(([a-z](?:\s*[,–-]\s*[a-z])+)\)",re.I)

def compile_caption(text):
    from panel_layout import caption_clauses as legacy_caption_clauses
    old=legacy_caption_clauses(text)
    matches=list(MARK.finditer(text))
    expected=sorted(set(m[1].lower() for m in matches))
    for m in GROUP.finditer(text):
        expected=sorted(set(expected)|set(re.findall(r"[a-z]",m[1].lower())))
    result=dict(old,expected_labels=expected,syntax_tree=[],semantic_groups={})
    if old["status"]=="explicit_clause_candidates":
        result["syntax_tree"]=[dict(kind="panel_clause",label=k,**v) for k,v in old["clauses"].items()]
        return result
    if GROUP.search(text):
        result["syntax_tree"]=[dict(kind="shared_scope",labels=re.findall(r"[a-z]",m[1].lower()),span=list(m.span())) for m in GROUP.finditer(text)]
        return result
    if not matches or len(expected)!=len(matches):return result
    # A list with explicit respectively, same number of labels and values.
    # Keep shared subject separately; never manufacture a contiguous source span.
    if re.search(r"\brespectively\b",text,re.I):
        nodes=[];clauses={}
        for part in re.finditer(r"((?:\([a-z]\)[, ]*(?:and\s+)?){2,})\s*:\s*([^;]+?)\s*,?\s*respectively",text,re.I):
            labels=[m[1].lower() for m in MARK.finditer(part[1])]
            phrase=part[2].strip()
            split=re.search(r"\bfrom\s+(.+)$",phrase,re.I)
            if not split:continue
            values=[x.strip() for x in re.split(r",\s*(?:and\s+)?|\s+and\s+",split[1]) if x.strip()]
            if len(values)!=len(labels) or len(set(labels))!=len(labels):continue
            subject=phrase[:split.start()].strip()
            nodes.append(dict(kind="parallel_group",labels=labels,values=values,shared_subject=subject,span=list(part.span())))
            marker_matches=list(MARK.finditer(part[1]))
            value_offset=part.start(2)+part[2].find(split[1])
            cursor=value_offset
            for label,marker,value in zip(labels,marker_matches,values):
                start=text.find(value,cursor,part.end(2))
                if start<0 or label in clauses:
                    return result
                clauses[label]=dict(text=value,marker_span=[part.start(1)+marker.start(),part.start(1)+marker.end()],
                    clause_span=[start,start+len(value)],shared_scope=subject,
                    scope_span=[part.start(2),part.start(2)+len(subject)])
                cursor=start+len(value)
        result["syntax_tree"]=nodes or [dict(kind="parallel_group_unresolved",span=[0,len(text)],labels=expected)]
        if set(clauses)==set(expected) and len(clauses)==len(matches):
            result.update(clauses=clauses,semantic_groups={k:v["shared_scope"] for k,v in clauses.items()},
                          grammar="explicit_parallel_groups",status="explicit_clause_candidates")
            result.pop("reason",None)
        return result
    pre=text[:matches[0].start()]
    wrapped=pre.rstrip().endswith("(") and text.rstrip().endswith(").")
    prefix=wrapped or pre.rstrip().endswith((":",";",".")) or bool(re.search(r"\b(?:at|of|for)\s*$",pre,re.I))
    if not prefix:return result
    clauses={}
    for i,m in enumerate(matches):
        end=matches[i+1].start() if i+1<len(matches) else len(text)
        raw=text[m.end():end]
        if i+1<len(matches):
            if not re.search(r"(?:[,;]|\band)\s*(?:and\s*)?$",raw,re.I):return result
            raw=re.sub(r"(?:[,;]\s*(?:and\s*)?|\s+and)\s*$","",raw,flags=re.I)
        elif wrapped:
            raw=re.sub(r"\)\.\s*$","",raw)
        value=raw.strip()
        if not value or re.fullmatch(r"(?:and|or|&|[,;:])+",value,re.I):return result
        start=m.end()+len(raw)-len(raw.lstrip())
        clauses[m[1].lower()]=dict(text=value,marker_span=list(m.span()),clause_span=[start,start+len(value)])
    result.update(status="explicit_clause_candidates",clauses=clauses,common_prefix=pre,
                  grammar="scoped_prefix",syntax_tree=[dict(kind="panel_clause",label=k,**v) for k,v in clauses.items()])
    result.pop("reason",None)
    return result
