from pathlib import Path
import sys,json
from PIL import Image
sys.path.insert(0,str(Path("skills/figure-rebuilt/scripts").resolve()))
from panel_geometry import region_proposals
from panel_glyphs import _match_glyph_group_at_scale
from panel_labels import detect_labels
root=Path("/workspace/figure-development")
case="PMC12029452-f10"
im=Image.open(root/"v03-source-comparison"/(case+"-pdf.png"))
expected=set("abcdef")
for width in (2826, 1200, 1000, 850, 748, 650, 550):
  x=im if width==im.width else im.resize((width,round(im.height*width/im.width)),Image.Resampling.LANCZOS)
  g=region_proposals(x)
  d=_match_glyph_group_at_scale(x,expected,g)
  best=sorted(d["families"],key=lambda z:z["mean_score"],reverse=True)[:1]
  print(json.dumps(dict(width=width,cores=len(g["dense_cores"]),status=d["status"],reason=d["reason"], labels=[c["label"] for c in d["candidates"]], best=[dict(labels=[i["label"] for i in b["top"]],min=b["min_score"],margin=b["min_margin"],coherent=b["coherent"]) for b in best])),flush=True)
