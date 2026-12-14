"""Geometry-derived local OCR probes: development candidate evidence only.

No reference boxes, labels or gold data read. All original and transformed
coordinates are retained; no unique panel identity is assigned here.
"""
from pathlib import Path
import json,sys,math,hashlib
import numpy as np,cv2,pytesseract
from PIL import Image,ImageOps
from concurrent.futures import ThreadPoolExecutor
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root.parent/'Figure-rebuilt-modular/skills/figure-rebuilt/scripts'))
from caption_compiler import compile_caption
from panel_labels import token_label
from panel_geometry import region_proposals,box_iou

def windows(im,g):
    W,H=im.size;out=[]
    def add(b,kind):
        q=[max(0,math.floor(b[0])),max(0,math.floor(b[1])),min(W,math.ceil(b[2])),min(H,math.ceil(b[3]))]
        if q[2]-q[0]<12 or q[3]-q[1]<8:return
        if any(box_iou(q,r['bbox_native'])>=.75 for r in out):return
        out.append(dict(bbox_native=q,kind=kind))
    # Prefer small image-only regions and avoid an enclosing parent figure.
    for x,y,z,t in sorted(g['gutter_regions'],key=lambda b:(b[2]-b[0])*(b[3]-b[1])):
        w,h=z-x,t-y
        if w<.12*W or h<.08*H or (w>.94*W and h>.94*H):continue
        add([x-.025*w,y-.025*h,x+.20*w,y+.13*h],'gutter_top_left')
        add([x+.10*w,t-.15*h,z-.10*w,t+.025*h],'gutter_bottom_band')
    for x,y,z,t in g['structural_cores']+g['dense_cores']:
        w,h=z-x,t-y
        if w<.10*W or h<.08*H:continue
        add([x-.025*w,y-.025*h,x+.22*w,y+.16*h],'core_top_left')
        add([x-.32*w,y-.18*h,x+.10*w,y+.035*h],'core_external_top_left')
        add([x+.08*w,t-.015*h,z-.08*w,t+.24*h],'core_external_bottom_band')
    return out[:36]

def views(crop):
    a=np.asarray(ImageOps.autocontrast(crop.convert('L')))
    yield 'contrast',a
    # Remove only long lines from a thresholded view, preserving the
    # unmodified contrast view and all provenance for review.
    _,ink=cv2.threshold(a,0,255,cv2.THRESH_BINARY_INV|cv2.THRESH_OTSU)
    h,w=ink.shape
    if ink.mean()>100:return
    horizontal=cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((1,max(12,round(.70*w))),np.uint8))
    vertical=cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((max(12,round(.80*h)),1),np.uint8))
    lines=cv2.bitwise_or(horizontal,vertical)
    if lines.any():
        clean=cv2.bitwise_and(ink,cv2.bitwise_not(lines))
        yield 'long_line_suppressed',255-clean

def ocr(im,roi,expected):
    q=roi['bbox_native'];crop=im.crop(q);out=[]
    for variant,a in views(crop):
        scale=min(6,120/a.shape[0])
        v=Image.fromarray(a).resize((max(1,round(a.shape[1]*scale)),max(1,round(a.shape[0]*scale))),Image.Resampling.LANCZOS)
        sx,sy=v.width/crop.width,v.height/crop.height
        padded=ImageOps.expand(v,12,fill=255)
        for mode in (7,11):
            try:d=pytesseract.image_to_data(padded,config=f'--psm {mode}',output_type=pytesseract.Output.DICT,timeout=2)
            except RuntimeError:continue
            for i,token in enumerate(d['text']):
                p=token_label(token)
                if not p or p[0] not in expected or float(d['conf'][i])<35:continue
                x,y,w,h=[int(d[k][i]) for k in ('left','top','width','height')]
                box=[q[0]+(x-12)/sx,q[1]+(y-12)/sy,q[0]+(x+w-12)/sx,q[1]+(y+h-12)/sy]
                box=[max(q[0],box[0]),max(q[1],box[1]),min(q[2],box[2]),min(q[3],box[3])]
                word=box[:]
                if p[1]=='attached':box[2]=box[0]+(box[2]-box[0])*p[2]/len(token.strip())
                if box[2]<=box[0] or box[3]<=box[1]:continue
                out.append(dict(label=p[0],kind=p[1],text=token,confidence=float(d['conf'][i]),bbox_native=box,word_bbox_native=word,search_bbox_native=q,window_kind=roi['kind'],transform=variant,psm=mode))
    return out

def job(f):
    expected=set(compile_caption(f['caption'])['expected_labels'])
    with Image.open(root/(f['name']+'-pdf.png')) as src:
        im=src.convert('RGB');g=region_proposals(im)
        ws=windows(im,g)
        hits=[h for q in ws for h in ocr(im,q,expected)]
    print(f['name'],'windows',len(ws),'hits',len(hits),flush=True)
    return dict(id=f['id'],name=f['name'],expected=sorted(expected),windows=ws,candidates=hits)

if __name__=='__main__':
    fs=json.loads((root.parent/'blind-v03-r2/inputs.json').read_text())['figures']
    alignment={r['id']:r for r in json.loads((root/'alignment.json').read_text())}
    native={r['id']:{v['label'] for v in r['candidates']} for r in json.loads((root/'highres_unassisted.json').read_text())}
    for r in json.loads((root/'followup/scale_predictions.json').read_text()):
        native[r['id']].update(v['label'] for v in r['candidates'])
    for r in json.loads((root/'followup/core_scale_predictions.json').read_text()):
        for v in r['runs']:native[r['id']].update(c['label'] for c in v['candidates'])
    pending=[]
    for f in fs:
        assert hashlib.sha256((root/(f['name']+'-pdf.png')).read_bytes()).hexdigest()==alignment[f['id']]['pdf_crop_sha256']
        if set(compile_caption(f['caption'])['expected_labels'])-native[f['id']]:pending.append(f)
    with ThreadPoolExecutor(max_workers=4) as ex:out=list(ex.map(job,pending))
    (root/'followup/region_ocr_predictions.json').write_text(json.dumps(out,indent=2))
