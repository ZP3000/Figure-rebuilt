"""Review-only extraction of explicitly aligned, rectangular PDF table rows.

Use repeated body rows to establish columns, not the apparent width of
one header word. This is intentionally bounded to tables with an external
top/header/bottom-rule envelope established by the caller. No imputation,
rowspan inference, chemical normalization, or mass balance.
"""
from __future__ import annotations
import re
from statistics import median

NUM=re.compile(r"[+\-−]?\d+(?:\.\d+)?\s*%?")
ID=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.+\-]{0,59}")
def box(w):return [w["x0"],w["top"],w["x1"],w["bottom"]]
def center(w):return (w["x0"]+w["x1"])/2
def union(ws):
    return [min(w["x0"] for w in ws),min(w["top"] for w in ws),
            max(w["x1"] for w in ws),max(w["bottom"] for w in ws)]

def rows(words, tolerance=2.):
    out=[]
    for w in sorted(words,key=lambda v:((v["top"]+v["bottom"])/2,v["x0"])):
        cy=(w["top"]+w["bottom"])/2
        if out and abs(cy-median((q["top"]+q["bottom"])/2 for q in out[-1]))<=tolerance:
            out[-1].append(w)
        else:out.append([w])
    return [sorted(r,key=lambda q:q["x0"]) for r in out]

def recover(words,header_bottom,key_pattern):
    header=[w for w in words if w["bottom"]<=header_bottom+1]
    body=[w for w in words if w["top"]>=header_bottom-1]
    rr=rows(body)
    # Require all body rows, same width, and literal sample code + numeric cells.
    # Incomplete tables stay with the older partial-row mechanism.
    if not 3<=len(rr)<=100:return None
    n=len(rr[0])
    if not 3<=n<=30 or any(len(r)!=n for r in rr):return None
    if any(not ID.fullmatch(r[0]["text"]) or not re.search(r"[A-Za-z]",r[0]["text"])
           or not all(NUM.fullmatch(w["text"]) for w in r[1:]) for r in rr):return None
    if len({r[0]["text"] for r in rr})!=len(rr):return None
    centers=[median(center(r[i]) for r in rr) for i in range(n)]
    gaps=[b-a for a,b in zip(centers,centers[1:])]
    if min(gaps)<13:return None
    for r in rr:
        for i,w in enumerate(r):
            gap=min(abs(centers[i]-c) for j,c in enumerate(centers) if j!=i)
            if abs(center(w)-centers[i])>min(9,.22*gap):return None
    bounds=[float("-inf")]+[(a+b)/2 for a,b in zip(centers,centers[1:])]+[float("inf")]
    cols=[[] for _ in centers]; spanning=[]
    # Join close words on the same baseline before allocating to a column.
    # Multi-column titles must remain separate, not split into invented leaf headers.
    for line in rows(header):
        groups=[]
        for w in line:
            if groups and w["x0"]-groups[-1][-1]["x1"]<=4.5:groups[-1].append(w)
            else:groups.append([w])
        for group in groups:
            x0,_,x1,_=union(group)
            matches=[i for i in range(n) if x0>=bounds[i]-6 and x1<=bounds[i+1]+6 and bounds[i]<=(x0+x1)/2<=bounds[i+1]]
            if len(matches)==1:cols[matches[0]].extend(group)
            else:spanning.append(group)
    if any(not c for c in cols):return None
    def literal(ws):
        return " ".join(w["text"] for row in rows(ws) for w in row)
    labels=[literal(c) for c in cols]
    if not key_pattern.fullmatch(labels[0]) or len(set(labels))!=n:return None
    # A second specimen-like column header is not a recipe column.
    if any(key_pattern.fullmatch(v) for v in labels[1:]):return None
    return dict(header=cols,rows=[[[w] for w in r] for r in rr],
                spanning_headers=spanning,column_centers=centers,
                extraction="rectangular_aligned_pdf_rows_review_required")
