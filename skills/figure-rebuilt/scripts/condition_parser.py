"""Literal property, unit, age and condition observations; no numerical extraction."""
from __future__ import annotations
import re

PROPERTIES={
 "compressive_strength":r"\bcompressive\s+strength\b",
 "flexural_strength":r"\bflexural\s+strength\b",
 "tensile_strength":r"\b(?:split(?:ting)?\s+)?tensile strength\b",
 "setting_time":r"\b(?:initial\s+|final\s+)?setting time\b",
 "fluidity":r"\bfluidity\b",
 "slump_flow":r"\bslump[\s-]+flow\b",
 "slump":r"\bslump\b(?![\s-]+flow)",
 "xrd":r"\b(?:XRD|X-ray diffraction)\b",
 "ftir":r"\bFT[ -]?IR\b",
 "tg_dtg":r"\b(?:TG\s*[-−–/]\s*DTG|TGA|TG|DTG|thermogravimetric(?: analysis)?)\b",
 "sem":r"\b(?:SEM|scanning electron microscop\w*|backscattered electron images?)\b",
 "eds":r"\b(?:EDS|EDX|energy.dispersive X.ray)\b",
 "nmr":r"\bNMR\b",
 "density":r"\bdensity\b",
 "porosity":r"\bporosity\b",
 "thermal_conductivity":r"\bthermal conductivity\b",
 "mass_change":r"\bmass change(?: rate)?\b",
 "activity_unspecified":r"\bactivity(?:\s+index)?\b",
 "workability":r"\bworkability\b",
 "micromorphology":r"\b(?:micromorphology|microscopic images?)\b",
 "adsorption_isotherm":r"\badsorption\s*[–−-]\s*desorption isotherms?\b",
}
# Retain only explicit words, no assumption that a property implies a unit.
UNITS={"MPa":r"(?<!\w)MPa(?!\w)","Pa":r"(?<!\w)Pa(?!\w)","kPa":r"(?<!\w)kPa(?!\w)","GPa":r"(?<!\w)GPa(?!\w)","percent":r"%",
       "mm":r"(?<!\w)mm(?!\w)","min":r"(?<!\w)min(?!\w)"}
AGE=re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*[- ]?\s*(days?|d|hours?|h)\b",re.I)
TEMP=re.compile(r"(?<![\w.])([−-]?\d+(?:\.\d+)?)\s*°\s*C\b",re.I)
# Relative cues must be syntactically tied to a measured quantity, not
# a mixture ratio, water/binder ratio or a compositional percentage.
MEASURE=r"(?:compressive\s+strength|flexural\s+strength|tensile\s+strength|strength|density|porosity|mass|modulus|thermal conductivity|fluidity)"
REL=re.compile(r"\b(?:(?:relative|normalized|normalised)\s+(?:change\s+(?:in|of)\s+)?"+MEASURE+
               r"|"+MEASURE+r"\s+(?:ratio|ration|retention|change\s+rate|change\s*\(\s*%\s*\))"
               r"|(?:ratio|retention|percentage\s+(?:change|increase|decrease))\s+(?:of|in)\s+(?:the\s+)?"+MEASURE+
               r")\b",re.I)
PRED=re.compile(r"\b(?:predict(?:ed|ion|ions|ive)?|simulat(?:ed|ion)|calculated|fitting|modelled|modeled|response surface)\b",re.I)
MEAS=re.compile(r"\b(?:measured|experimental|observed|actual)\b",re.I)
def hit(kind,value,m,**attrs):
    return dict(kind=kind,value=value,span=list(m.span()),literal=m.group(),**attrs)
def observations(s):
    out=[]
    for prop,pattern in PROPERTIES.items():
        for m in re.finditer(pattern,s,re.I):out.append(hit("property",prop,m))
    # Short caption labels "Compressive" and "Flexural" are literal
    # shorthand only; callers require a strength context before binding.
    m=re.fullmatch(r"\s*(compressive|flexural)\s*\.?\s*",s,re.I)
    if m:
        out.append(hit("property_shorthand",m[1].lower()+"_strength",m))
    for m in AGE.finditer(s):
        unit="h" if m[2].lower().startswith("h") else "d"
        out.append(hit("duration",m[1],m,unit=unit,normalized_hours=float(m[1])*(1 if unit=="h" else 24)))
    for m in TEMP.finditer(s):out.append(hit("temperature",m[1].replace("−","-"),m,unit="degC"))
    for kind,pattern in (("relative_quantity",REL),("predicted_origin",PRED),("measured_origin",MEAS)):
        for m in pattern.finditer(s):out.append(hit(kind,True,m))
    for unit,pattern in UNITS.items():
        for m in re.finditer(pattern,s):out.append(hit("unit",unit,m))
    return sorted(out,key=lambda v:(v["span"],v["kind"]))
