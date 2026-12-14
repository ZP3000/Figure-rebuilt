"""Paper-local specimen roster backed by literal mixture-table rows."""
from __future__ import annotations
import re

MIX=re.compile(r"\b(?:mix(?:ing|ture)?\s+(?:proportions?|formulations?|designs?|compositions?|ratios?)|mix\s+ratios?|mixture\s+ratios?|proportions?\s+of\s+(?:the\s+)?(?:mix(?:ture)?s?|specimens?|samples?)|mix(?:ture)?\s+parameters?|compositions?\s+of\s+(?:cement paste|concrete|mortar|lightweight composite)|(?:cementitious|grouting)\s+material\s+proportioning\s+program)\b",re.I)
KEY=re.compile(r"^(?:samples?|specimens?|mix(?:ture)?(?:\s+(?:id|no\.?|code|number|name))?|sample\s+(?:id|no\.?|code|number|name)|specimen\s+(?:id|no\.?|code|number|name)|designation|mixture\s+designation|code|materials?\s+number|mark\s+of\s+compositions?|denomination)$",re.I)
CODE=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.+\-]{0,59}")
ALIAS_GROUP=re.compile(r"([A-Za-z0-9][A-Za-z0-9_.+\-]{0,59})\s*\(([^()]+)\)")

def is_recipe_caption(text):
    """Reject composition characterisation tables even if a sample column exists."""
    if not MIX.search(text):return False
    if re.search(r"\b(?:chemical|elemental|oxide|mineral(?:ogical)?)\s+compositions?\b|\b(?:XRF|EDS|EDX)\b",text,re.I):
        return False
    return True

def expand_cells(rows):
    """Expand only explicit DOM spans, retaining original cell locators.
    
    Reject holes, overlap, out-of-range spans, header/body crossing and
    cells with merged data columns; no guess about implicit blank cells.
    """
    if not rows or len(rows)>5000:raise ValueError("unsupported_row_count")
    grid=[{} for _ in rows]
    for i,r in enumerate(rows):
        col=0
        for c in r["cells"]:
            while col in grid[i]:col+=1
            rs,cs=c["rowspan"],c["colspan"]
            if not 1<=rs<=len(rows)-i or not 1<=cs<=100 or col+cs>200:
                raise ValueError("invalid_cell_span")
            if not r["header"] and cs!=1:raise ValueError("merged_data_columns")
            for j in range(i,i+rs):
                if rows[j]["header"]!=r["header"]:raise ValueError("span_crosses_header_boundary")
                for k in range(col,col+cs):
                    if k in grid[j]:raise ValueError("overlapping_cell_span")
                    grid[j][k]=c
            col+=cs
    width=max((max(r,default=-1)+1 for r in grid),default=0)
    if not width or any(set(r)!=set(range(width)) for r in grid):
        raise ValueError("ragged_expanded_rows")
    return [[r[k] for k in range(width)] for r in grid]

def codes_from_cell(value):
    if CODE.fullmatch(value):return [value]
    m=ALIAS_GROUP.fullmatch(value)
    if not m:return []
    codes=[m[1]]+[x.strip() for x in m[2].split(",")]
    # Parenthetical aliases must be explicit, individually valid codes.
    # Preserve separate specimen identities even if recipe is shared.
    if len(codes)<2 or len(codes)!=len(set(codes)) or not all(CODE.fullmatch(x) and re.search(r"\d",x) for x in codes):
        return []
    return codes

def registry(index,graph):
    found={};skipped=[]
    for t in index.tables:
        if not is_recipe_caption(t["caption"]):continue
        rows=t["rows"];head_count=sum(r["header"] for r in rows)
        if not head_count or head_count==len(rows) or not all(r["header"]==(i<head_count) for i,r in enumerate(rows)):
            skipped.append(dict(table_id=t["table_id"],reason="noncontiguous_header"));continue
        try:grid=expand_cells(rows)
        except ValueError as e:
            skipped.append(dict(table_id=t["table_id"],reason=str(e)));continue
        cols=[]
        for i in range(len(grid[0])):
            hs=[]
            for row in grid[:head_count]:
                c=row[i]
                if not hs or hs[-1]["locator"]!=c["locator"]:hs.append(c)
            cols.append(hs)
        matches=[i for i,hs in enumerate(cols) if KEY.fullmatch(hs[-1]["text"])]
        if len(matches)!=1 or len(cols)<2:
            skipped.append(dict(table_id=t["table_id"],reason="no_unique_specimen_header"));continue
        k=matches[0];cap=graph.source(t["caption_locator"],t["caption"])
        spanning=[graph.source(c["locator"],c["text"]) for c in t.get("spanning_headers",[]) if c["text"]]
        for row,c in zip(rows[head_count:],grid[head_count:]):
            label=c[k]["text"];codes=codes_from_cell(label)
            # A row-spanned specimen identifier describes a group, not
            # necessarily one recipe. Do not create an assumed recipe.
            if c[k]["rowspan"]!=1 or not codes or not any(v["text"] for i,v in enumerate(c) if i!=k):continue
            evidence=[cap,graph.source(c[k]["locator"],label),*spanning]
            values=[]
            for i,(hs,v) in enumerate(zip(cols,c)):
                if i==k or not hs[-1]["text"] or not v["text"]:continue
                headers=[h["text"] for h in hs if h["text"]]
                he=[graph.source(h["locator"],h["text"]) for h in hs if h["text"]]
                ve=graph.source(v["locator"],v["text"])
                evidence.extend(he+[ve])
                values.append(dict(header=" / ".join(headers),header_path=headers,value=v["text"],
                                   header_evidence=he,value_evidence=ve,explicit_rowspan=v["rowspan"]))
            if not values:continue
            row_id=graph.node("MixtureRow",[t["table_id"],row["locator"]],table_id=t["table_id"],
                              literal_specimen_cell=label,specimen_codes=codes,cells=values,unassigned_spanning_header_evidence=spanning,
                              structure_status=t.get("structure_status","native_table_structure"))
            for code in codes:
                found.setdefault(code,[]).append(dict(row_id=row_id,evidence=evidence,values=values,shared_recipe=len(codes)>1,partial=t.get("structure_status") in ("partial_pdf_alignment_review_required","rectangular_aligned_pdf_rows_review_required")))
    result={}
    for code,rows in sorted(found.items()):
        sid=graph.node("Specimen",code,code=code,scope="document_local")
        conflict=len(rows)>1 or any(r["partial"] for r in rows)
        for r in rows:
            graph.edge("defined_in_table",sid,r["row_id"],r["evidence"],
                       "review_required" if conflict else "explicit_candidate",
                       "partial_pdf_recipe_review_required" if r["partial"] else "multiple_recipe_rows" if conflict else "shared_literal_recipe_row_distinct_specimen" if r["shared_recipe"] else "literal_mixture_table_row",
                       alternatives=[q["row_id"] for q in rows if q!=r],rule="specimen_table")
        result[code]=dict(node_id=sid,ambiguous=conflict,rows=rows)
    return result,skipped

def mentions(s,roster):
    out=[]
    for code in sorted(roster,key=lambda v:(-len(v),v)):
        pattern=r"(?<![\w\-])(?<!\w\.)"+re.escape(code)+r"(?![\w\-]|\.\w)"
        for m in re.finditer(pattern,s):
            out.append(dict(code=code,span=list(m.span()),text=m.group()))
    out.sort(key=lambda v:(v["span"][0],-len(v["text"])))
    return [v for v in out if not any(q["span"][0]<=v["span"][0] and q["span"][1]>=v["span"][1] and len(q["text"])>len(v["text"]) for q in out)]
