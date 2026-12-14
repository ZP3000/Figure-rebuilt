import json,hashlib,math
from pathlib import Path
from PIL import Image,ImageDraw
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
a=json.load(open('manual_review_coordinates.json'));src=json.load(open('sources.json'))
m=dict(evaluation_kind='new_doi_geometry_oracle_R4',source_mode='complete PMC figure assets',figures=src)
g=dict(annotation_method='Single assistant reviewer; manual approximate visual boxes before detector run. Label coordinates are oracle anchor rectangles, not glyph OCR gold. No caption evaluation; all visually separable numbered regions are included.',figures=[])
for f in src:
 W,H=f['image_size'];w,h=f['review_size']
 def box(b):return [max(0,math.floor(b[0]*W/w)),max(0,math.floor(b[1]*H/h)),min(W,math.ceil(b[2]*W/w)),min(H,math.ceil(b[3]*H/h))]
 panels=[dict(label=l,bbox_px=box(b),label_bbox_px=box(q),caption_text=None) for l,b,q in a[f['name']]]
 for p in panels:
  x,y,z,t=p['bbox_px'];a0,b0,c0,d0=p['label_bbox_px']
  assert x<=a0<c0<=z and y<=b0<d0<=t,(f['name'],p)
 g['figures'].append(dict(id=f['id'],answerable=True,image_sha256=f['image_sha256'],caption_sha256=hashlib.sha256(f['caption'].encode()).hexdigest(),panels=panels,shared_regions=[]))
 im=Image.open(f['image']).convert('RGB');d=ImageDraw.Draw(im)
 for p in panels:
  d.rectangle(p['bbox_px'],outline='red',width=2);d.rectangle(p['label_bbox_px'],outline='blue',width=2)
 im.thumbnail((450,550));im.save(f['name']+'-gold-overlay.jpg',quality=65)
Path('inputs.json').write_text(json.dumps(m,indent=2,ensure_ascii=False));g['inputs_sha256']=sha('inputs.json')
Path('gold.json').write_text(json.dumps(g,indent=2,ensure_ascii=False))
print('figures',len(src),'panels',sum(len(v['panels']) for v in g['figures']),'DOI',len({v['doi'] for v in src}))
