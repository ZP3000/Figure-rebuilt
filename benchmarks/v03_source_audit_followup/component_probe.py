"""Local glyph+punctuation component proposal, not an accepted label decision."""
from pathlib import Path
import json,sys,math
from PIL import Image,ImageOps
import numpy as np,cv2,pytesseract
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root.parent/'Figure-rebuilt-modular/skills/figure-rebuilt/scripts'))
from panel_geometry import region_proposals
from panel_labels import token_label
from caption_compiler import compile_caption
from region_ocr_probe import windows

def probe(im,expected):
    out=[]
    for roi in windows(im,region_proposals(im)):
        if roi['kind'] not in ('gutter_top_left','core_external_top_left','core_top_left'):continue
        q=roi['bbox_native'];a=np.asarray(ImageOps.autocontrast(im.crop(q).convert('L')))
        h,w=a.shape
        _,ink=cv2.threshold(a,0,255,cv2.THRESH_BINARY_INV|cv2.THRESH_OTSU)
        if ink.mean()>100:continue
        _,_,stats,_=cv2.connectedComponentsWithStats(ink,8)
        comps=[list(map(int,s)) for s in stats[1:] if s[4]>=3]
        proposals=[]
        # Search glyph-like components and a small adjacent dot. A dot
        # must lie near the baseline and to the right of the main stroke.
        for x,y,bw,bh,area in comps:
            if not (5<=bh<=.65*h and .20<=bw/bh<=1.20 and .08<=area/(bw*bh)<=.90):continue
            for xx,yy,ww,hh,aa in comps:
                if not (0<=xx-x-bw<=.65*bh and .08*bh<=hh<=.45*bh and .08*bh<=ww<=.45*bh):continue
                if abs((yy+hh)-(y+bh))>.22*bh:continue
                b=[x,min(y,yy),xx+ww,max(y+bh,yy+hh)]
                if b not in proposals:proposals.append(b)
        for b in proposals[:12]:
            x,y,z,t=b;p=a[y:t,x:z]
            v=Image.fromarray(p).resize((max(1,round(80*p.shape[1]/p.shape[0])),80),Image.Resampling.LANCZOS)
            v=ImageOps.expand(v,16,fill=255)
            for mode in (7,10):
                try:d=pytesseract.image_to_data(v,config=f'--psm {mode}',output_type=pytesseract.Output.DICT,timeout=2)
                except RuntimeError:continue
                for token,conf in zip(d['text'],d['conf']):
                    p=token_label(token)
                    if not p or p[0] not in expected or p[1]!='explicit' or not token.strip().endswith('.') or float(conf)<65:continue
                    out.append(dict(label=p[0],kind='explicit',text=token,confidence=float(conf),bbox_native=[x+q[0],y+q[1],z+q[0],t+q[1]],search_bbox_native=q,window_kind=roi['kind'],psm=mode,source='component_dot_ocr'))
    return out

if __name__=='__main__':
    fs=json.loads((root.parent/'blind-v03-r2/inputs.json').read_text())['figures']
    pools=json.loads((root/'followup/combined_candidate_pool.json').read_text())
    results=[]
    for f in fs:
        expected=set(compile_caption(f['caption'])['expected_labels'])
        strong={v['label'] for v in pools[f['id']] if v['kind']!='bare' or v['stage'].startswith('core_')}
        if not expected-strong:continue
        with Image.open(root/(f['name']+'-pdf.png')) as im:out=probe(im.convert('RGB'),expected)
        print(f['name'],'missing explicit/template',sorted(expected-strong),'hits',[(v['label'],v['bbox_native'],v['confidence']) for v in out],flush=True)
        results.append(dict(id=f['id'],name=f['name'],candidates=out))
    (root/'followup/component_predictions.json').write_text(json.dumps(results,indent=2))
