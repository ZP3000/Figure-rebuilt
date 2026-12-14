"""Freeze geometry-only annotations before any candidate inference."""
from pathlib import Path
import math,json,hashlib
from PIL import Image,ImageDraw
R=Path('.')
src=json.loads((R/'sources.json').read_text())
ann=json.loads((R/'manual_geometry_review.json').read_text())
assert {r['name'] for r in src}==set(ann)
inputs=[];gold=[]
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
for f in src:
 a=ann[f['name']];W,H=f['image_size'];w,h=f['review_size']
 def coords(b):
  return [max(0,round(b[0]*W/w)),max(0,round(b[1]*H/h)),min(W,round(b[2]*W/w)),min(H,round(b[3]*H/h))]
 assert sha(f['image'])==f['image_sha256']
 labels=[];panels=[]
 for l,p,q in a['panels']:
  q=coords(q)
  assert q[0]<q[2] and q[1]<q[3]
  labels.append(dict(label=l,bbox_px=q,source='manual_anchor_geometry_diagnostic'))
  if p is not None:
   p=coords(p)
   # Include visible label where the approximate body rectangle was a
   # pixel or two narrower than the manually identified anchor.
   p=[min(p[0],q[0]),min(p[1],q[1]),max(p[2],q[2]),max(p[3],q[3])]
   panels.append(dict(label=l,bbox_px=p,label_bbox_px=q))
 shared=[dict(bbox_px=coords(v[:4]),role=v[4]) for v in a.get('shared',[])]
 inputs.append(dict(**f,labels=labels))
 gold.append(dict(id=f['id'],image_sha256=f['image_sha256'],answerable=a.get('answerable',True),panels=panels,shared_regions=shared,reason=a.get('reason'),note=a.get('note')))
 im=Image.open(f['image']).convert('RGB');d=ImageDraw.Draw(im)
 for q in panels:d.rectangle(q['bbox_px'],outline='green',width=3)
 for q in labels:d.rectangle(q['bbox_px'],outline='orange',width=2)
 for q in shared:d.rectangle(q['bbox_px'],outline='blue',width=3)
 im.thumbnail((500,650));im.save(f['name']+'-gold-review.jpg',quality=35,optimize=True)
with open('inputs.json','x') as o:json.dump(dict(mode='manual_anchor_only_geometry_holdout',figures=inputs),o,indent=2,ensure_ascii=False)
with open('gold.json','x') as o:json.dump(dict(annotation='Visual rectangles and anchor windows from original PMC figure assets before prediction; one assistant reviewer; no independent human adjudication. Shared region retained as separately identified geometry. No OCR or caption scoring.',inputs_sha256=sha('inputs.json'),figures=gold),o,indent=2,ensure_ascii=False)
print('figures',len(gold),'answerable',sum(g['answerable'] for g in gold),'panels',sum(len(g['panels']) for g in gold),'DOI',len({f['doi'] for f in inputs}))
