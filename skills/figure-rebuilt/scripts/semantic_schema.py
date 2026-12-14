"""Deterministic, document-local evidence graph; no accepted scientific facts."""
from __future__ import annotations
import hashlib,json,re
from pathlib import Path

VERSION="0.1"
STATUSES={"explicit_candidate","corroborated_candidate","review_required","rejected"}

def digest(value):
    return hashlib.sha256(value if isinstance(value,bytes) else value.encode("utf-8")).hexdigest()

def canonical(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)

def identity(kind,*parts):
    return kind+":"+digest(canonical(parts))

def normalize_doi(doi):
    d=re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)","",doi.strip(),flags=re.I).lower()
    if not re.fullmatch(r"10\.\d{4,9}/\S+",d):raise ValueError("invalid DOI")
    return d

class EvidenceGraph:
    def __init__(self,doi,source_bytes,source_kind):
        self.source_sha256=digest(source_bytes)
        self.doi=normalize_doi(doi)
        self.document_id=identity("document",self.doi,self.source_sha256)
        self.nodes={};self.edges={};self.sources={}
        self.source_kind=source_kind
        self.document=self.node("Document",self.document_id,doi=self.doi,source_sha256=self.source_sha256,source_kind=source_kind)
    def node(self,kind,key,**data):
        id=identity(kind,self.document_id,key)
        row=dict(id=id,kind=kind,**data)
        if id in self.nodes and self.nodes[id]!=row:raise ValueError("conflicting node identity "+id)
        self.nodes[id]=row;return id
    def source(self,locator,text,span=None,source_kind=None):
        """Offsets are in normalized extracted text, never raw file byte offsets."""
        a,b=span if span is not None else (0,len(text))
        if not isinstance(a,int) or not isinstance(b,int) or not 0<=a<b<=len(text):raise ValueError("invalid source span")
        id=identity("evidence",self.document_id,locator,digest(text),a,b,source_kind or self.source_kind)
        row=dict(id=id,document_id=self.document_id,source_sha256=self.source_sha256,source_kind=source_kind or self.source_kind,
                 locator=locator,text=text[a:b],span=[a,b],container_text=text,container_sha256=digest(text),offset_space="extracted_text_unicode")
        if id in self.sources and self.sources[id]!=row:raise ValueError("conflicting evidence")
        self.sources[id]=row;return id
    def edge(self,kind,source,target,evidence,status="explicit_candidate",reason="",alternatives=(),rule=None):
        if source not in self.nodes or target not in self.nodes:raise ValueError("unknown edge endpoint")
        if not evidence or any(e not in self.sources for e in evidence):raise ValueError("missing evidence")
        if status not in STATUSES:raise ValueError("invalid status")
        r=dict(kind=kind,source=source,target=target,evidence_ids=sorted(set(evidence)),status=status,
               reason=reason,alternatives=sorted(set(alternatives)),rule=rule or kind,rule_version=VERSION)
        id=identity("edge",self.document_id,r)
        self.edges[id]=dict(id=id,**r);return id
    def export(self):
        result=dict(schema_version=VERSION,document_id=self.document_id,doi=self.doi,source_sha256=self.source_sha256,
                    status="review_required",downstream_eligible=False,nodes=sorted(self.nodes.values(),key=lambda x:x["id"]),
                    edges=sorted(self.edges.values(),key=lambda x:x["id"]),sources=sorted(self.sources.values(),key=lambda x:x["id"]))
        validate(result);return result

def validate(graph):
    if graph.get("downstream_eligible") is not False:raise ValueError("unverified graph cannot be eligible")
    def index(rows):
        r={v["id"]:v for v in rows}
        if len(r)!=len(rows):raise ValueError("duplicate identity")
        return r
    n=index(graph["nodes"]);e=index(graph["sources"]);index(graph["edges"])
    for v in e.values():
        a,b=v["span"];t=v["container_text"]
        if not 0<=a<b<=len(t) or t[a:b]!=v["text"] or digest(t)!=v["container_sha256"]:raise ValueError("evidence text mismatch")
        if v["source_sha256"]!=graph["source_sha256"] or v["document_id"]!=graph["document_id"]:raise ValueError("cross-source evidence")
    for v in graph["edges"]:
        if v["source"] not in n or v["target"] not in n or not v["evidence_ids"] or not set(v["evidence_ids"])<=e.keys() or v["status"] not in STATUSES:raise ValueError("invalid edge")
        if not set(v["alternatives"])<=n.keys():raise ValueError("unknown alternative")
    canonical(graph)
    return True
