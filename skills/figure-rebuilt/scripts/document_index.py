"""Local JATS and PMC HTML index. Preserve DOM paths and native cross-references."""
from __future__ import annotations
import re
from pathlib import Path
from lxml import etree,html
from semantic_schema import normalize_doi,digest

def text(el):
    return " ".join("".join(el.itertext()).split())

def number(s,kind):
    m=re.match(r"^\s*"+kind+r"\s*([Ss]?\d+)\s*[.:]?\s*$",s,re.I)
    return m[1].upper() if m else None

class DocumentIndex:
    def __init__(self,path,doi=None):
        self.path=Path(path);self.raw=self.path.read_bytes();self.sha256=digest(self.raw)
        self.kind="jats_xml" if self.path.suffix.lower() in (".xml",".nxml") else "pmc_html"
        if self.kind=="jats_xml":
            root=etree.fromstring(self.raw,parser=etree.XMLParser(resolve_entities=False,no_network=True,load_dtd=False))
            # JATS normally has no namespace; tolerate default namespace.
            for el in root.iter():
                if isinstance(el.tag,str):el.tag=etree.QName(el).localname
            self.root=root
            articles=root.xpath("self::article|.//article[not(ancestor::article)]")
            if len(articles)!=1:raise ValueError("expected one article")
            self.article=articles[0];body=self.article.xpath("./body")
            if len(body)!=1:raise ValueError("missing article body")
            self.body=body[0]
            values=self.article.xpath("./front/article-meta/article-id[@pub-id-type='doi']/text()")
        else:
            self.root=html.fromstring(self.raw)
            articles=self.root.xpath("//article")
            if len(articles)!=1:raise ValueError("expected one HTML article")
            self.article=articles[0]
            body=self.article.xpath(".//section[@aria-label='Article content']")
            self.body=body[0] if len(body)==1 else self.article
            values=self.root.xpath("//meta[@name='citation_doi']/@content")
        if not values:raise ValueError("DOI missing from document")
        ds={normalize_doi(x) for x in values}
        if len(ds)!=1 or doi is not None and normalize_doi(doi) not in ds:raise ValueError("DOI mismatch")
        self.doi=next(iter(ds))
        self.figures=self._figures();self.tables=self._tables();self.references=self._references()
        # Explicit variant definitions are often in the methods or results
        # rather than a figure caption. Preserve whole native paragraph.
        self.definition_sources=[]
        for el in self.body.xpath(".//p[not(ancestor::fig or ancestor::figure or ancestor::table-wrap or ancestor::table or ancestor::ref-list or ancestor::figcaption)]"):
            value=text(el)
            if "represents the incorporation of" in value.lower():
                self.definition_sources.append((self.loc(el),value))
    def loc(self,el):
        return dict(dom_path=el.getroottree().getpath(el),element_id=el.get("id"))
    def _figures(self):
        out={};self.skipped_figures=[];duplicates=set()
        for el in self.body.xpath(".//fig" if self.kind=="jats_xml" else ".//figure"):
            heads=el.xpath("./label" if self.kind=="jats_xml" else "./h1|./h2|./h3|./h4|./h5|./h6")
            caps=el.xpath("./caption" if self.kind=="jats_xml" else "./figcaption")
            if len(heads)!=1 or len(caps)>1:
                self.skipped_figures.append(dict(element_id=el.get("id"),reason="missing_or_multiple_heading_caption"));continue
            heading=text(heads[0]);n=number(heading,r"Fig(?:ure)?\.?")
            # PMC/PLOS may put the complete caption in the figure heading.
            # Preserve the whole literal heading as the source container.
            if not caps and self.kind=="pmc_html":
                m=re.match(r"^\s*Fig(?:ure)?\.?\s*([Ss]?\d+)\s*[.:]\s*\S",heading,re.I)
                if m:n=m[1].upper();caps=heads
            # ACS PMC figures sometimes use a numeric-only heading ("1.").
            # Accept it only when the explicit element identifier agrees.
            if not n and len(caps)==1 and self.kind=="pmc_html":
                h=re.fullmatch(r"\s*([Ss]?\d+)\s*\.?\s*",heading)
                ident=re.fullmatch(r"fig(?:ure)?([Ss]?\d+)",el.get("id",""),re.I)
                if h and ident and h[1].upper()==ident[1].upper():n=h[1].upper()
            if not n or len(caps)!=1:
                self.skipped_figures.append(dict(element_id=el.get("id"),reason="unresolved_figure_heading_or_caption"));continue
            if n in out or n in duplicates:
                out.pop(n,None);duplicates.add(n)
                self.skipped_figures.append(dict(element_id=el.get("id"),reason="duplicate_figure_number",figure_id=n));continue
            cap=text(caps[0])
            if not cap:continue
            out[n]=dict(figure_id=n,element_id=el.get("id"),caption=cap,locator=self.loc(caps[0]))
        return out
    def _tables(self):
        out=[]
        els=self.body.xpath(".//table-wrap" if self.kind=="jats_xml" else ".//section[contains(concat(' ',normalize-space(@class),' '),' tw ')]")
        for el in els:
            tabs=el.xpath(".//table")
            caps=el.xpath("./caption" if self.kind=="jats_xml" else "./div[contains(concat(' ',normalize-space(@class),' '),' caption ')]")
            if len(tabs)!=1 or len(caps)!=1:continue
            table=tabs[0];rows=[]
            for tr in table.xpath(".//tr"):
                cells=[]
                for c in tr.xpath("./th|./td"):
                    cells.append(dict(text=text(c),locator=self.loc(c),rowspan=int(c.get("rowspan","1")),colspan=int(c.get("colspan","1")),tag=c.tag))
                if cells:rows.append(dict(cells=cells,header=bool(tr.xpath("ancestor::thead")) or all(c["tag"]=="th" for c in cells),locator=self.loc(tr)))
            out.append(dict(table_id=el.get("id") or self.loc(el)["dom_path"],caption=text(caps[0]),caption_locator=self.loc(caps[0]),rows=rows))
        return out
    def _references(self):
        by_id={f["element_id"]:n for n,f in self.figures.items() if f["element_id"]}
        out=[]
        for p in self.body.xpath(".//p[not(ancestor::fig or ancestor::figure or ancestor::table-wrap or ancestor::table or ancestor::ref-list or ancestor::figcaption)]"):
            value=text(p)
            if not value:continue
            for a in p.xpath(".//xref[@ref-type='fig']" if self.kind=="jats_xml" else ".//a[starts-with(@href,'#')]"):
                ids=a.get("rid","").split() if self.kind=="jats_xml" else [a.get("href","")[1:]]
                for id in ids:
                    if id in by_id:out.append(dict(figure_id=by_id[id],text=value,reference_text=text(a),locator=self.loc(p),link_locator=self.loc(a)))
        return out
