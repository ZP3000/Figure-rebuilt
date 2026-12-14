"""Explicit derived specimen definitions, never extrapolate naming patterns."""
from __future__ import annotations
import re

# Narrow grammar: a code represents incorporation of a literal additive
# amount into one explicitly named base using an explicitly named method.
RULE=re.compile(r"(?<![\w.-])([A-Za-z0-9][A-Za-z0-9_.-]+)\s+represents\s+the\s+incorporation\s+of\s+"
                r"(\d+(?:\.\d+)?\s*%\s+[^.;]{1,60}?)\s+into\s+([A-Za-z0-9][A-Za-z0-9_.-]+)"
                r"\s+using\s+the\s+([^.;]{1,60}?)\s+mixing\s+method\b",re.I)

def register_variants(index,g,roster):
    sources=[(f["locator"],f["caption"]) for f in index.figures.values()]
    sources+=getattr(index,"definition_sources",[])
    found={}
    for loc,txt in sources:
        for m in RULE.finditer(txt):
            code,additive,base,method=m.groups()
            if code in roster or base not in roster or code==base:continue
            # Exact identity and literal additive. No dosage-basis inference.
            ev=g.source(loc,txt,list(m.span()))
            found.setdefault(code,{}).setdefault((base,additive,method),set()).add(ev)
    for code,defs in sorted(found.items()):
        sid=g.node("Specimen",code,code=code,scope="document_local")
        alternatives=[]
        for (base,additive,method),evidence in sorted(defs.items()):
            base_id=roster[base]["node_id"]
            vid=g.node("SpecimenVariant",[code,base,additive,method],code=code,base_specimen_id=base_id,
                       additive_literal=additive,mixing_method_literal=method,mass_basis="unspecified")
            alternatives.append((vid,base_id,sorted(evidence)))
        for vid,bid,es in alternatives:
            g.edge("defined_as_variant",sid,vid,es,"review_required" if len(alternatives)>1 else "explicit_candidate",
                   "literal_definition_not_complete_recipe",alternatives=[x[0] for x in alternatives if x[0]!=vid])
            g.edge("variant_base_specimen",vid,bid,es,"review_required" if len(alternatives)>1 else "explicit_candidate",
                   "base_recipe_is_not_identical_to_variant")
        roster[code]=dict(node_id=sid,ambiguous=len(alternatives)!=1,rows=[],variant=True)
