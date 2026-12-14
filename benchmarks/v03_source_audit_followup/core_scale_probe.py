"""Development-only dense-core normalized glyph evidence, no gold input."""
from pathlib import Path
import json,sys,hashlib,math
from PIL import Image
import numpy as np
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root.parent/'Figure-rebuilt-modular/skills/figure-rebuilt/scripts'))
from caption_compiler import compile_caption
from panel_geometry import region_proposals
from panel_glyphs import match_glyph_group
def probe(im,expected,geometry):
    cores=geometry['dense_cores']
    if not 3<=len(cores)==len(expected)<=8:return []
    widths=[c[2]-c[0] for c in cores]
    if max(widths)/min(widths)>1.35:return []
    W,H=im.size
    out=[]
    for target in (200,260,340):
        factor=target/float(np.median(widths))
        size=(max(1,round(W*factor)),max(1,round(H*factor)))
        if size[0]*size[1]>10_000_000:continue
        view=im.resize(size,Image.Resampling.LANCZOS)
        sx,sy=size[0]/W,size[1]/H
        cores2=[[round(b[0]*sx),round(b[1]*sy),round(b[2]*sx),round(b[3]*sy)] for b in cores]
        result=match_glyph_group(view,expected,dict(dense_cores=cores2))
        def box(b):return [b[0]/sx,b[1]/sy,b[2]/sx,b[3]/sy]
        candidates=[dict(v,bbox_native=box(v['bbox_px'])) for v in result['candidates']]
        out.append(dict(target_core_width=target,scale=[sx,sy],size=size,candidates=candidates,evidence=result))
    return out
if __name__=='__main__':
    fs=json.loads((root.parent/'blind-v03-r2/inputs.json').read_text())['figures']
    alignment={r['id']:r for r in json.loads((root/'alignment.json').read_text())}
    out=[]
    for f in fs:
        p=root/(f['name']+'-pdf.png')
        assert hashlib.sha256(p.read_bytes()).hexdigest()==alignment[f['id']]['pdf_crop_sha256']
        with Image.open(p) as src:
            im=src.convert('RGB')
            r=probe(im,set(compile_caption(f['caption'])['expected_labels']),region_proposals(im))
        out.append(dict(id=f['id'],name=f['name'],runs=r))
        if r:print(f['name'],[(v['target_core_width'],v['evidence']['status'],v['evidence']['reason'],len(v['candidates'])) for v in r],flush=True)
    (root/'followup/core_scale_predictions.json').write_text(json.dumps(out,indent=2))
