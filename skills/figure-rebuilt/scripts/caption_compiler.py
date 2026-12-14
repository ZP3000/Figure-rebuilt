"""Source-spanned caption compiler: literal clauses, groups and scopes."""
from __future__ import annotations
import re
MARK=re.compile(r"\(([A-Za-z])\)")
GROUP=re.compile(r"\(([A-Za-z](?:\s*[,–—-]\s*[A-Za-z])+)\)")
HEAD=re.compile(r"^\s*Fig(?:ure)?\.?\s*[Ss]?\d+\s*[.:]?\s*",re.I)
SEP=re.compile(r"(?:[,;.:]|\band)\s*$",re.I)

def trim(s,a,b,chars=" \t\n\r,;:"):
    while a<b and s[a] in chars:a+=1
    while b>a and s[b-1] in chars:b-=1
    return a,b

def node(s,kind,a,b,**extra):
    return dict(kind=kind,span=[a,b],text=s[a:b],**extra)

def compile_caption(s):
    matches=list(MARK.finditer(s));groups=list(GROUP.finditer(s))
    labels=sorted({m[1].lower() for m in matches}|{x.lower() for g in groups for x in re.findall(r"[A-Za-z]",g[1])})
    result=dict(caption=s,status="review_required",clauses={},common_prefix="",expected_labels=labels,
                ast=[],grammar="unresolved",reason="unresolved_syntax")
    pairs={};stack=[]
    for i,c in enumerate(s):
        if c=="(":stack.append(i)
        elif c==")":
            if not stack:return dict(result,reason="unbalanced_parentheses")
            pairs[stack.pop()]=i
    if stack:return dict(result,reason="unbalanced_parentheses")
    if not matches and not groups:return dict(result,reason="no_explicit_panel_markers")
    if groups:
        tokens=sorted([(m,False) for m in matches]+[(g,True) for g in groups],key=lambda t:t[0].start())
        result["common_prefix"]=s[:tokens[0][0].start()]
        result["ast"]=[node(s,"shared_intro",0,tokens[0][0].start())]
        seen=set()
        for i,(m,group) in enumerate(tokens):
            ids=re.findall(r"[A-Za-z]",m[1].lower())
            boundary=tokens[i+1][0].start() if i+1<len(tokens) else len(s)
            a,b=trim(s,m.end(),boundary)
            if i+1==len(tokens):
                outer=next((q for q,r in pairs.items() if q<tokens[0][0].start() and r>=m.end()
                            and re.fullmatch(r"[\s.]*",s[r+1:])),None)
                if outer is not None:b=min(b,pairs[outer]);a,b=trim(s,a,b)
            result["ast"].append(node(s,"shared_label_group" if group else "individual_clause",
                                        m.start(),b,labels=ids,clause_span=[a,b],scope=s[a:b]))
            if len(ids)==1 and ids[0] not in seen and s[a:b]:
                result["clauses"][ids[0]]=dict(text=s[a:b],marker_span=list(m.span()),clause_span=[a,b],
                                               association_kind="partial_literal")
            seen.update(ids)
        result["reason"]="shared_group_requires_scope_review"
        return result
    names=[m[1].lower() for m in matches]
    if len(names)!=len(set(names)):return dict(result,reason="duplicate_panel_markers")
    first,last=matches[0],matches[-1]
    wrapper=next(((a,b) for a,b in sorted(pairs.items(),reverse=True)
                  if a<first.start() and b>=last.end() and not s[a+1:first.start()].strip()
                  and re.fullmatch(r"[\s.]*",s[b+1:])),None)
    end=wrapper[1] if wrapper else len(s)
    prefix=s[:wrapper[0] if wrapper else first.start()]
    prefix_ok=bool(wrapper or not prefix.strip() or prefix.rstrip().endswith((":",";","."))
                   or re.search(r"\bat\s*$",prefix,re.I) or HEAD.fullmatch(prefix))
    if prefix_ok:
        result["common_prefix"]=prefix
        result["ast"].append(node(s,"shared_intro",0,len(prefix)))
        i=0;clauses={};ast=result["ast"]
        while i<len(matches):
            m=matches[i];j=i
            while j+1<len(matches) and re.fullmatch(r"\s*(?:,\s*)?(?:and\s*)?",s[matches[j].end():matches[j+1].start()],re.I):j+=1
            boundary=matches[j+1].start() if j+1<len(matches) else end
            raw=s[matches[j].end():boundary]
            if j+1<len(matches) and not SEP.search(raw):return dict(result,reason="ambiguous_clause_delimiter")
            a,b=trim(s,matches[j].end(),boundary)
            if j+1<len(matches):
                terminal=re.search(r"\s+and\s*$",s[a:b],re.I)
                if terminal:b=a+terminal.start();a,b=trim(s,a,b)
            if not s[a:b] or re.fullmatch(r"(?:and|or|&|[-–—])\.?",s[a:b],re.I):
                return dict(result,reason="empty_or_grouped_clause")
            if j>i:
                rm=re.fullmatch(r"\s*:\s*(.+?)\s+from\s+(.+?),?\s+respectively\.?\s*;?\s*",raw,re.I|re.S)
                if not rm:
                    ast.append(node(s,"shared_scope_unresolved",m.start(),boundary,labels=names[i:j+1]))
                    return dict(result,reason="shared_group_requires_scope_review")
                la=matches[j].end()+rm.start(2);lb=matches[j].end()+rm.end(2)
                items=[];pos=la
                for sep in re.finditer(r",\s*(?:and\s+)?|\s+and\s+",s[la:lb],re.I):
                    items.append(trim(s,pos,la+sep.start()));pos=la+sep.end()
                items.append(trim(s,pos,lb))
                if len(items)!=j-i+1 or any(not s[x:y] for x,y in items):
                    return dict(result,reason="respectively_cardinality_mismatch")
                scope=rm[1].strip()
                ast.append(node(s,"respectively_group",m.start(),boundary,labels=names[i:j+1],scope=scope,
                                 items=[node(s,"literal_item",x,y) for x,y in items]))
                for k,(x,y) in zip(range(i,j+1),items):
                    clauses[names[k]]=dict(text=s[x:y],marker_span=list(matches[k].span()),clause_span=[x,y],
                                           shared_scope=scope,association_kind="respectively_literal")
            else:
                clauses[names[i]]=dict(text=s[a:b],marker_span=list(m.span()),clause_span=[a,b],
                                       association_kind="explicit_literal")
                ast.append(node(s,"individual_clause",m.start(),b,label=names[i],clause_span=[a,b]))
            i=j+1
        result.update(clauses=clauses,status="explicit_clause_candidates",grammar="scoped_prefix")
        result.pop("reason",None);return result
    from panel_layout import caption_clauses
    old=caption_clauses(s)
    if old["status"]=="explicit_clause_candidates":
        old.update(expected_labels=labels,ast=[node(s,"individual_clause",*c["clause_span"],label=l)
                                               for l,c in old["clauses"].items()])
        return old
    return dict(result,reason=old.get("reason","ambiguous_marker_grammar"))
