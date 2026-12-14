from pathlib import Path
import json,sys,math,hashlib
import numpy as np,cv2,pytesseract
from PIL import Image,ImageOps,ImageDraw
from concurrent.futures import ThreadPoolExecutor
root=Path(__file__).resolve().parent
old=root.parent/'blind-v03-r2'
sys.path.insert(0,str(root.parent/'Figure-rebuilt-modular/skills/figure-rebuilt/scripts'))
from panel_labels import token_label
from panel_geometry import box_iou
align={r['id']:r for r in json.loads((root/'alignment.json').read_text())}
inputs=json.loads((old/'inputs.json').read_text())['figures'];gold=json.loads((old/'gold.json').read_text())['figures']
def transform(b,m):
 q=np.array([[b[0],b[1],1],[b[2],b[1],1],[b[0],b[3],1],[b[2],b[3],1]])@m.T
 return [float(q[:,0].min()),float(q[:,1].min()),float(q[:,0].max()),float(q[:,1].max())]
def to_int(b,size):return [max(0,math.floor(b[0])),max(0,math.floor(b[1])),min(size[0],math.ceil(b[2])),min(size[1],math.ceil(b[3]))]
def matrices(a):
 m=np.array(a['warp'],float)
 m=np.diag([a['pdf_size'][0]/a['jpeg_size'][0],a['pdf_size'][1]/a['jpeg_size'][1]])@m
 return m,cv2.invertAffineTransform(m)
def run_ocr(im,roi,back):
 crop=im.crop(roi).convert('L')
 # identical output canvas height, preserve aspect ratio; source
 # resolution (not mere enlargement) is the experimental variable.
 scale=120/crop.height
 v=crop.resize((max(1,round(crop.width*scale)),120),Image.Resampling.LANCZOS)
 sx=v.width/crop.width;sy=v.height/crop.height
 out=[]
 for mode in (7,11,10):
  for kind,view in [('gray',v),('inverted',ImageOps.invert(v))] if mode==10 else [('gray',v)]:
   img=ImageOps.expand(view,12,fill=255)
   try:d=pytesseract.image_to_data(img,config=f'--psm {mode}',output_type=pytesseract.Output.DICT,timeout=2)
   except RuntimeError:continue
   for i,t in enumerate(d['text']):
    if not t.strip():continue
    x,y,w,h=[int(d[k][i]) for k in ('left','top','width','height')]
    q=[roi[0]+(x-12)/sx,roi[1]+(y-12)/sy,roi[0]+(x+w-12)/sx,roi[1]+(y+h-12)/sy]
    raw=q[:];parsed=token_label(t)
    if parsed and parsed[1]=='attached':q[2]=q[0]+(q[2]-q[0])*parsed[2]/len(t.strip())
    out.append(dict(text=t,confidence=float(d['conf'][i]),mode=mode,transform=kind,
      label=parsed[0] if parsed else None,bbox_jpeg=transform(q,back),word_bbox_jpeg=transform(raw,back)))
 return out
jobs=[]
for f,g in zip(inputs,gold):
 if not g['answerable']:continue
 a=align[f['id']];assert a['alignment_verified']
 m,back=matrices(a)
 for p in g['panels']:
  b=p['label_bbox_px'];w=b[2]-b[0];h=b[3]-b[1]
  # Human-window diagnostic only; no true label or tight glyph box
  # passed to OCR, and identical physical area for two inputs.
  q=to_int([b[0]-.45*w,b[1]-.45*h,b[2]+.45*w,b[3]+.45*h],a['jpeg_size'])
  r=to_int(transform(q,m),a['pdf_size'])
  jobs.append((f,p,q,r,m,back))
def process(job):
 f,p,q,r,m,back=job
 with Image.open(old/f['image']) as im:lo=run_ocr(im,q,np.eye(2,3))
 with Image.open(root/(f['name']+'-pdf.png')) as im:hi=run_ocr(im,r,back)
 result=dict(id=f['id'],name=f['name'],label=p['label'],reference_bbox=p['label_bbox_px'],search_bbox_jpeg=q,search_bbox_pdf=r,low=lo,high=hi)
 for k in ('low','high'):
  h=[v for v in result[k] if v['label']==p['label'] and v['confidence']>=35]
  result[k+'_identity']=bool(h)
  result[k+'_best_iou']=max([box_iou(v['bbox_jpeg'],p['label_bbox_px']) for v in h]or[0])
  result[k+'_competing']=sorted({v['label'] for v in result[k] if v['label'] and v['label']!=p['label'] and v['confidence']>=65})
 return result
if __name__=='__main__':
 with ThreadPoolExecutor(max_workers=4) as e:
  rows=list(e.map(process,jobs))
 (root/'local_results.json').write_text(json.dumps(rows,indent=2))
 for k in ('low','high'):
  print(k,'identity',sum(r[k+'_identity'] for r in rows),'spatial',sum(r[k+'_best_iou']>=.5 for r in rows),'competing',sum(bool(r[k+'_competing']) for r in rows))
 for f in inputs:
  rr=[r for r in rows if r['id']==f['id']]
  if rr:print(f['name'],len(rr),[(k,sum(r[k+'_identity'] for r in rr),sum(r[k+'_best_iou']>=.5 for r in rr)) for k in ('low','high')])
