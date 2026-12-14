"""Frozen 51463ad label detection, two source resolutions; no gold during inference."""
from pathlib import Path
import sys,json,hashlib,gzip,math
import numpy as np,cv2
from PIL import Image
from concurrent.futures import ThreadPoolExecutor
def transform(b,m):
 q=np.array([[b[0],b[1],1],[b[2],b[1],1],[b[0],b[3],1],[b[2],b[3],1]])@m.T
 return [float(q[:,0].min()),float(q[:,1].min()),float(q[:,0].max()),float(q[:,1].max())]
def matrices(a):
 m=np.array(a["warp"],float)
 m=np.diag([a["pdf_size"][0]/a["jpeg_size"][0],a["pdf_size"][1]/a["jpeg_size"][1]])@m
 return m,cv2.invertAffineTransform(m)
root=Path(__file__).resolve().parent
dev=root.parent/'Figure-rebuilt-modular'
sys.path.insert(0,str(dev/'skills/figure-rebuilt/scripts'))
from caption_compiler import compile_caption
from panel_geometry import region_proposals,box_iou
from panel_labels import detect_labels
inputs=json.loads((root.parent/'blind-v03-r2/inputs.json').read_text())['figures']
alignment={r['id']:r for r in json.loads((root/'alignment.json').read_text())}
def infer(f):
 a=alignment[f['id']]
 assert a['alignment_verified']
 path=root/(f['name']+'-pdf.png')
 assert hashlib.sha256(path.read_bytes()).hexdigest()==a['pdf_crop_sha256']
 with Image.open(path) as im:
  expected=set(compile_caption(f['caption'])['expected_labels'])
  d=detect_labels(im,expected,region_proposals(im),local_budget=12)
 _,back=matrices(a)
 hits=[dict(v,bbox_jpeg=transform(v['bbox_px'],back)) for v in d['candidates']]
 print(f['name'],len(hits),flush=True)
 return dict(id=f['id'],name=f['name'],expected=sorted(expected),candidates=hits,detection=d)
if __name__=='__main__':
 with ThreadPoolExecutor(max_workers=3) as e:res=list(e.map(infer,inputs))
 (root/'highres_unassisted.json').write_text(json.dumps(res,indent=2,ensure_ascii=False))
 # Open the old references only after inference output is saved.
 gold=json.loads((root.parent/'blind-v03-r2/gold.json').read_text())['figures']
 old=json.loads(gzip.decompress((dev/'benchmarks/v03_modular_checkpoint/r2-predictions.json.gz').read_bytes()))
 assert old==json.loads((root.parent/'v03-modular-release-results/r2-predictions.json').read_text())
 bas={r['id']:r['result']['ocr_evidence']['candidates'] for r in old['figures']}
 hi={r['id']:r['candidates'] for r in res}
 audited={(r['id'],r['label']):r['tight_visible_ink_bbox'] for r in json.loads((root/'audit_scored.json').read_text())}
 scores=[]
 for g in gold:
  if not g['answerable']:continue
  for t in g['panels']:
   row=dict(id=g['id'],label=t['label'])
   for k,cands,bkey in [('jpeg',bas[g['id']],'bbox_px'),('pdf',hi[g['id']],'bbox_jpeg')]:
    c=[v[bkey] for v in cands if v['label']==t['label']]
    row[k+'_identity']=bool(c)
    row[k+'_old_iou']=max([box_iou(t['label_bbox_px'],v) for v in c]or[0])
    if (g['id'],t['label']) in audited:
     row[k+'_tight_iou']=max([box_iou(audited[g['id'],t['label']],v) for v in c]or[0])
   scores.append(row)
 (root/'unassisted_scores.json').write_text(json.dumps(scores,indent=2))
 for k in ('jpeg','pdf'):
  print(k,'identities',sum(r[k+'_identity'] for r in scores),'old spatial',sum(r[k+'_old_iou']>=.5 for r in scores),'audited tight spatial',sum(r.get(k+'_tight_iou',0)>=.5 for r in scores))
 print('identity gains/losses',sum(r['pdf_identity'] and not r['jpeg_identity'] for r in scores),sum(r['jpeg_identity'] and not r['pdf_identity'] for r in scores))
