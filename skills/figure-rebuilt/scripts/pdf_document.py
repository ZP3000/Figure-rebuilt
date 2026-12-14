"""PDF-only source adapter. No fabricated DOM, no network, no OCR of body.

The native PDF geometry is a candidate, and scanned/ambiguous pages abstain.
Every text source carries a reproducible page/line or table-cell locator.
"""
from __future__ import annotations
import io,re,math
from pathlib import Path
import pdfplumber
import pypdfium2
from semantic_schema import canonical,digest,normalize_doi
from figure_inventory import candidates,propose,box,union
from specimen_registry import is_recipe_caption,KEY,CODE

DOI=re.compile(r"10\.\d{4,9}/[A-Za-z0-9._()/;-]+")
TABLE=re.compile(r"^Table\s+(\d+)\.\s+")
FIG=re.compile(r"\bFig(?:ure)?\.?\s+([Ss]?\d+)(?![A-Za-z0-9])",re.I)

def normalized(s):return " ".join(s.split())

def page_lines(p):
    return p.extract_text_lines(x_tolerance=1)

class PDFDocument:
    def __init__(self,path,doi=None):
        self.path=Path(path);self.raw=self.path.read_bytes();self.sha256=digest(self.raw);self.kind="pdf_native"
        self.figures={};self.tables=[];self.references=[];self.skipped_figures=[];self.skipped_pdf_tables=[];self.unpaired_caption_candidates=[]
        self._sources={};self.definition_sources=[]
        with pdfplumber.open(io.BytesIO(self.raw)) as pdf:
            first=pdf.pages[0].extract_text(x_tolerance=1) or ""
            ds={normalize_doi(x.rstrip(".;")) for x in DOI.findall(first)}
            if len(ds)!=1:raise ValueError("PDF first-page DOI missing or ambiguous")
            self.doi=next(iter(ds))
            if doi is not None and normalize_doi(doi)!=self.doi:raise ValueError("DOI mismatch")
            self.pages=len(pdf.pages);found={};body=[]
            for n,pg in enumerate(pdf.pages,1):
                p=pg.dedupe_chars(tolerance=1)
                lines=page_lines(p)
                # Same inventoried geometry, with spacing fixed for native captions.
                caps=candidates(p,lines=lines)
                for c in caps:
                    # Reject repeated text layer fragments with no credible
                    # figure immediately above. Do not repair spelling.
                    g=propose(p,c,caps);ps=g.get("proposals",[])
                    if not ps:
                        self.unpaired_caption_candidates.append(dict(figure_id=c["figure_id"],page=n,reason="no_graphic_proposal",caption=c["caption"]));continue
                    v=ps[0];b=v["bbox_pt"];gap=v["gap_pt"]
                    if not 2<=gap<=35 or b[2]-b[0]<50 or b[3]-b[1]<30:
                        self.unpaired_caption_candidates.append(dict(figure_id=c["figure_id"],page=n,reason="unsupported_crop_gap_or_size",caption=c["caption"]));continue
                    if len(ps)>1 and ps[1]["gap_pt"]<=gap+8:
                        self.unpaired_caption_candidates.append(dict(figure_id=c["figure_id"],page=n,reason="competing_crop_proposals",caption=c["caption"]));continue
                    # Native image envelopes are stronger than invisible
                    # overlay rules. Include nearby image group only if
                    # connected vertically or side-by-side.
                    native=[list(box(x)) for x in p.images if x["bottom"]<=c["bbox_pt"][1]+1
                            and x["top"]>=b[1]-10 and x["bottom"]>=b[1] and x["x1"]>b[0] and x["x0"]<b[2]]
                    if native:
                        nb=list(union(native))
                        # No crop expansion across text/caption.
                        if nb[3]<=c["bbox_pt"][1] and c["bbox_pt"][1]-nb[3]<=35:
                            # Panel letters and axes may be native text outside
                            # the embedded image. Retain the visible extension
                            # when it is local to the image envelope.
                            if b[0]>=nb[0]-25 and b[1]>=nb[1]-25 and b[2]<=nb[2]+25 and b[3]<=nb[3]+30:
                                b=list(union([nb,b]))
                            else:
                                b=nb
                    loc=dict(page=n,kind="caption_lines",line_indices=c["caption_line_indices"],bbox_pt=c["bbox_pt"],
                             extraction="dedupe_chars_1pt_x_tolerance_1")
                    cap=normalized(c["caption"])
                    if re.search(r"\b(?:the|and|of|with|in|for|to|at|a|an)\s*$",cap,re.I):
                        repaired=self._duplicate_layer_caption(n,p,c,cap)
                        if repaired is None:
                            self.skipped_figures.append(dict(figure_id=c["figure_id"],page=n,reason="truncated_caption_candidate",caption=cap));continue
                        cap,loc=repaired
                    self._record(loc,cap)
                    found.setdefault(c["figure_id"],[]).append(dict(figure_id=c["figure_id"],element_id=None,caption=cap,
                          locator=loc,page=n,bbox_pt=b,geometry=g,status="pdf_caption_crop_candidate"))
                for j,l in enumerate(lines):
                    s=normalized(l["text"])
                    if not s:continue
                    loc=dict(page=n,kind="native_line",line_index=j,bbox_pt=list(box(l)),extraction="dedupe_chars_1pt_x_tolerance_1")
                    if "represents the incorporation of" in s.lower():
                        self._record(loc,s);self.definition_sources.append((loc,s))
                    for m in FIG.finditer(s):
                        if m.start()==0 and re.match(r"\s*[:.]",s[m.end():]):continue
                        self._record(loc,s)
                        body.append(dict(figure_id=m[1].upper(),text=s,reference_text=m.group(),locator=loc,link_locator=loc))
                self._tables(p,n,lines)
            for k,rows in found.items():
                # Identical literal duplicates only if crop and page agree.
                if len(rows)==1:self.figures[k]=rows[0]
                else:
                    a=rows[0]
                    same=all(r["page"]==a["page"] and r["caption"]==a["caption"] and
                             max(abs(x-y) for x,y in zip(r["bbox_pt"],a["bbox_pt"]))<=5 for r in rows)
                    if same:self.figures[k]=a
                    else:self.skipped_figures.append(dict(figure_id=k,reason="competing_pdf_caption_or_geometry",candidates=rows))
            self.references=[r for r in body if r["figure_id"] in self.figures]
            # Only full line used as evidence for references; no fabricated link locator.
            for r in self.references:r["reference_text"]=r["text"]
    def _duplicate_layer_caption(self,n,p,c,prefix):
        """Only repair a truncated caption when two exact duplicate native
        text blocks independently contain the same complete literal.
        PDFium reading order can separate overlaid font layers which
        pdfplumber's geometric reading order interleaves.
        """
        a,b,z,t=c["bbox_pt"]
        region=[max(0,a-6),max(0,b-5),min(p.width,z+20),min(p.height,t+15)]
        doc=pypdfium2.PdfDocument(self.raw)
        try:
            page=doc[n-1]
            try:
                tp=page.get_textpage()
                try:
                    raw=tp.get_text_bounded(left=region[0],bottom=page.get_height()-region[3],
                                            right=region[2],top=page.get_height()-region[1])
                finally:tp.close()
            finally:page.close()
        finally:doc.close()
        raw=normalized(raw)
        # Split only at literal repeat of the same figure identifier.
        mark=re.compile(r"Fig(?:ure)?\.?\s*"+re.escape(c["figure_id"])+r"\s*[:.]",re.I)
        hits=list(mark.finditer(raw))
        if len(hits)!=2 or hits[0].start()!=0:return None
        x=raw[:hits[1].start()].strip();y=raw[hits[1].start():].strip()
        if x!=y or not x.startswith(prefix) or not x.endswith("."):return None
        return x,dict(page=n,kind="duplicate_native_caption_layers",bbox_pt=region,
                      extraction="pdfium_bounded_two_identical_literal_copies",raw_text_sha256=digest(raw))
    def _record(self,loc,s):
        k=canonical(loc)
        if k in self._sources and self._sources[k]!=s:raise ValueError("conflicting PDF source locator")
        self._sources[k]=s
    def source_text(self,loc):return self._sources.get(canonical(loc))
    def _tables(self,p,n,lines):
        for j,l in enumerate(lines):
            cap=normalized(l["text"])
            if not TABLE.match(cap) or not is_recipe_caption(cap):continue
            loc=dict(page=n,kind="table_caption",line_index=j,bbox_pt=list(box(l)),extraction="dedupe_chars_1pt_x_tolerance_1")
            # Only consider a table immediately below its caption, with
            # full-width top/header/bottom rules. Ignore later tables.
            edges=[e for e in p.horizontal_edges if e["width"]>=.45*p.width and l["bottom"]<e["top"]<l["bottom"]+350]
            edges.sort(key=lambda e:e["top"])
            rules=[]
            for e in edges:
                if not rules or e["top"]-rules[-1]["top"]>2:rules.append(e)
            if len(rules)<3 or rules[0]["top"]-l["bottom"]>25:
                self.skipped_pdf_tables.append(dict(page=n,caption=cap,reason="no_bounded_table_rules"));continue
            a=rules[0]
            same=[q for q in rules[1:] if abs(a["x0"]-q["x0"])+abs(a["x1"]-q["x1"])<=20]
            if len(same)<2:
                self.skipped_pdf_tables.append(dict(page=n,caption=cap,reason="no_full_width_header_bottom_rules"));continue
            h,b=same[:2]
            if b["top"]-a["top"]<20 or max(abs(a["x0"]-q["x0"])+abs(a["x1"]-q["x1"]) for q in (h,b))>20:
                self.skipped_pdf_tables.append(dict(page=n,caption=cap,reason="ambiguous_table_rules"));continue
            bounds=(a["x0"],a["top"],a["x1"],b["top"])
            crop=p.crop(bounds)
            # Fully ruled grids only. Do not assign merged blank cells
            # from nearby text. Keep unsupported table as raw evidence.
            ts=crop.find_tables()
            if len(ts)!=1:
                self._record(loc,cap)
                raw=normalized(crop.extract_text(x_tolerance=1) or "")
                rawloc=dict(page=n,kind="bounded_table_text",bbox_pt=list(bounds),extraction="dedupe_chars_1pt_x_tolerance_1")
                if raw:self._record(rawloc,raw)
                partial=self._rectangular_rows(crop,n,loc,cap,h["top"])
                if partial is None:partial=self._partial_rows(crop,n,loc,cap,h["top"])
                if partial is not None:self.tables.append(partial)
                self.skipped_pdf_tables.append(dict(page=n,caption=cap,reason="complex_or_unruled_table",locator=rawloc,text=raw,partial_rows_retained=partial is not None));continue
            t=ts[0];rows=[]
            if not t.rows:continue
            ok=True
            for i,row in enumerate(t.rows):
                cells=[]
                for cell in row.cells:
                    if cell is None:ok=False;break
                    s=normalized(p.crop(cell).extract_text(x_tolerance=1) or "")
                    if not s:ok=False;break
                    cl=dict(page=n,kind="ruled_table_cell",bbox_pt=list(cell),extraction="dedupe_chars_1pt_x_tolerance_1")
                    self._record(cl,s)
                    cells.append(dict(text=s,locator=cl,rowspan=1,colspan=1,tag="th" if i==0 else "td"))
                if not ok:break
                rows.append(dict(cells=cells,header=i==0,locator=dict(page=n,kind="table_row",bbox_pt=list(row.bbox))))
            if not ok or not rows or len(rows)<2:
                self.skipped_pdf_tables.append(dict(page=n,caption=cap,reason="merged_or_empty_cells"));continue
            self._record(loc,cap)
            self.tables.append(dict(table_id=f"page{n}-table{j}",caption=cap,caption_locator=loc,rows=rows))
    def _rectangular_rows(self,crop,n,loc,cap,header_bottom):
        from pdf_aligned_table import recover,rows,union as word_union
        m=recover(crop.extract_words(x_tolerance=1),header_bottom,KEY)
        if m is None:return None
        def cell(ws,tag):
            ws=[w for row in rows(ws) for w in row]
            text=normalized(" ".join(w["text"] for w in ws))
            cl=dict(page=n,kind="aligned_pdf_words",bbox_pt=word_union(ws),word_boxes=[list(box(w)) for w in ws],extraction="dedupe_chars_1pt_x_tolerance_1")
            self._record(cl,text)
            return dict(text=text,locator=cl,rowspan=1,colspan=1,tag=tag)
        heads=[cell(ws,"th") for ws in m["header"]]
        table_rows=[dict(cells=heads,header=True,locator=dict(page=n,kind="aligned_pdf_header",bbox_pt=list(union([c["locator"]["bbox_pt"] for c in heads]))))]
        for r in m["rows"]:
            cells=[cell(ws,"td") for ws in r]
            table_rows.append(dict(cells=cells,header=False,locator=dict(page=n,kind="aligned_pdf_row",bbox_pt=list(union([c["locator"]["bbox_pt"] for c in cells])))))
        # Keep spanning headings as raw source, not assumed unit or material assignments.
        self._record(loc,cap)
        return dict(table_id=f"page{n}-rectangular-{loc['line_index']}",caption=cap,caption_locator=loc,rows=table_rows,structure_status=m["extraction"],
                    spanning_headers=[cell(ws,"th") for ws in m["spanning_headers"]])

    def _partial_rows(self,crop,n,loc,cap,header_bottom):
        """Recover only words directly aligned to a sample row. No span fill.
        The explicit header rule and word positions constrain columns;
        all inferred table structures remain review-only.
        """
        words=crop.extract_words(x_tolerance=1)
        header=[w for w in words if w["bottom"]<=header_bottom+1]
        body=[w for w in words if w["top"]>=header_bottom-1]
        keys=[w for w in header if KEY.fullmatch(w["text"])]
        if len(keys)!=1:return None
        key=keys[0];kc=(key["x0"]+key["x1"])/2
        # The bottom header row supplies leaf labels; a centered spanning
        # header is not a material column. Accept only single leaf words.
        bottom=max((w["bottom"] for w in header),default=0)
        leaf=[w for w in header if bottom-w["bottom"]<=2.5 and w is not key]
        # Combine adjacent words of a multiword leaf header.
        groups=[]
        for w in sorted(leaf,key=lambda w:w["x0"]):
            if groups and w["x0"]-groups[-1][-1]["x1"]<=4:
                groups[-1].append(w)
            else:groups.append([w])
        columns=[([key],kc)]+[(g,(g[0]["x0"]+g[-1]["x1"])/2) for g in groups]
        # A header on an earlier row, such as W/B, is retained as a note,
        # not silently aligned with any sample.
        columns.sort(key=lambda q:q[1])
        if len(columns)<3 or columns[0][0]!=[key]:return None
        if min(b[1]-a[1] for a,b in zip(columns,columns[1:]))<15:return None
        def cell(ws,tag):
            bb=list(union([box(w) for w in ws]));v=normalized(" ".join(w["text"] for w in ws))
            cl=dict(page=n,kind="aligned_pdf_words",bbox_pt=bb,word_boxes=[list(box(w)) for w in ws],extraction="dedupe_chars_1pt_x_tolerance_1")
            self._record(cl,v)
            return dict(text=v,locator=cl,rowspan=1,colspan=1,tag=tag)
        hs=[cell(g,"th") for g,_ in columns]
        if len({c["text"] for c in hs})!=len(hs):return None
        seeds=[w for w in body if abs((w["x0"]+w["x1"])/2-kc)<=max(8,.7*(key["x1"]-key["x0"]))
               and CODE.fullmatch(w["text"]) and re.search(r"[A-Za-z]",w["text"]) and re.search(r"\d",w["text"])]
        if len(seeds)<2 or len({w["text"] for w in seeds})!=len(seeds):return None
        centers=[(w["top"]+w["bottom"])/2 for w in seeds]
        if min(abs(a-b) for i,a in enumerate(centers) for b in centers[i+1:])<5:return None
        rows=[dict(cells=hs,header=True,locator=dict(page=n,kind="aligned_pdf_header",bbox_pt=list(union([box(w) for g,_ in columns for w in g]))))]
        for seed,cy in sorted(zip(seeds,centers),key=lambda q:q[1]):
            cells=[cell([seed],"td")]
            for k,(g,cx) in enumerate(columns[1:],1):
                # Require direct baseline and horizontal agreement. In
                # particular a centered value between rows is never filled.
                radius=min(12,.28*min(abs(cx-other) for _,other in columns if other!=cx))
                vs=[w for w in body if abs((w["top"]+w["bottom"])/2-cy)<=1.8 and
                    abs((w["x0"]+w["x1"])/2-cx)<=radius and w is not seed
                    and re.fullmatch(r"[−-]?\d+(?:\.\d+)?%?",w["text"])]
                if len(vs)==1:cells.append(cell(vs,"td"))
                else:cells.append(dict(text="",locator=None,rowspan=1,colspan=1,tag="td"))
            if not any(c["text"] for c in cells[1:]):continue
            rows.append(dict(cells=cells,header=False,locator=dict(page=n,kind="aligned_pdf_row",bbox_pt=list(box(seed)))))
        if len(rows)<3:return None
        self._record(loc,cap)
        return dict(table_id=f"page{n}-partial-{loc['line_index']}",caption=cap,caption_locator=loc,rows=rows,
                    structure_status="partial_pdf_alignment_review_required")

    def render(self,n,dpi=216):
        if not 144<=dpi<=360:raise ValueError("unsupported dpi")
        f=self.figures[n]
        with pdfplumber.open(io.BytesIO(self.raw)) as pdf:
            p=pdf.pages[f["page"]-1];b=f["bbox_pt"]
            crop=p.crop(b,strict=True);im=crop.to_image(resolution=dpi).original.convert("RGB")
            words=crop.extract_words(x_tolerance=1)
            objects=[]
            for kind in ("line","rect","curve","image"):
                for i,o in enumerate(p.objects.get(kind,[])):
                    q=list(box(o))
                    if q[0]>=b[0] and q[1]>=b[1] and q[2]<=b[2] and q[3]<=b[3]:
                        objects.append(dict(kind=kind,index=i,bbox_pt=q,stroking_color=o.get("stroking_color"),non_stroking_color=o.get("non_stroking_color")))
            native=dict(page=f["page"],bbox_pt=b,dpi=dpi,image_size=list(im.size),
                        page_to_crop_scale=[im.width/(b[2]-b[0]),im.height/(b[3]-b[1])],
                        words=words,objects=objects,caption_locator=f["locator"],status="native_evidence_candidates")
        if digest(self.path.read_bytes())!=self.sha256:raise ValueError("PDF changed")
        return im,native
