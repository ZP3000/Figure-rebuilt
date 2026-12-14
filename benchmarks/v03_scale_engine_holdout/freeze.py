from pathlib import Path
import json,hashlib,math
import numpy as np
from PIL import Image,ImageDraw
r=Path('.');a=json.load(open('manual_review_coordinates.json'));src=json.load(open('sources-final.json'))
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
inputs=dict(schema_version='0.3',source_mode='PMC single original figure assets',evaluation_kind='new_doi_holdout_r3',figures=[])
gold=dict(schema_version='0.3',annotation_method='Single assistant reviewer, visual panel boundaries and tight ink marker ROIs prepared before detector inference. Labels include visible punctuation; source-image pixels; no OCR or prediction overlays. Approximate manual panel boxes. No independent second reviewer.',figures=[])
for f in src:
 n=f['name'];x=a[n];assert sha(f['image'])==f['image_sha256']
 im=Image.open(f['image']).convert('RGB');W,H=im.size;w,h=f['review_size']
 def coord(b):
  return [max(0,math.floor(b[0]*W/w)),max(0,math.floor(b[1]*H/h)),min(W,math.ceil(b[2]*W/w)),min(H,math.ceil(b[3]*H/h))]
 panels=[]
 for l,b,q,c in x['panels']:
  b=coord(b);q=coord(q);p=np.asarray(im.crop(q)).astype('int16')
  if x.get('color')=='yellow':mask=(p[:,:,0]>115)&(p[:,:,1]>115)&(p[:,:,0]-p[:,:,2]>35)&(p[:,:,1]-p[:,:,2]>35)
  else:mask=p.mean(axis=2)<128
  yy,xx=np.where(mask)
  assert len(xx)>0,(n,l,q)
  tight=[q[0]+int(xx.min()),q[1]+int(yy.min()),q[0]+int(xx.max())+1,q[1]+int(yy.max())+1]
  panels.append(dict(label=l,bbox_px=b,label_bbox_px=tight,label_search_bbox_px=q,caption_text=c))
  assert 0<=tight[0]<tight[2]<=W and 0<=tight[1]<tight[3]<=H
 row=dict(id=f['id'],image_sha256=f['image_sha256'],caption_sha256=hashlib.sha256(f['caption'].encode()).hexdigest(),answerable=x.get('answerable',True),panels=panels,shared_regions=[])
 for k in ('reason','note'):
  if k in x:row[k]=x[k]
 gold['figures'].append(row)
 inputs['figures'].append(f)
 # Generate separate enlarged label-only visual audit (no algorithm output).
 crops=[]
 for p in panels:
  q=p['label_search_bbox_px'];v=im.crop(q);d=ImageDraw.Draw(v);b=p['label_bbox_px'];d.rectangle((b[0]-q[0],b[1]-q[1],b[2]-q[0]-1,b[3]-q[1]-1),outline='lime')
  v=v.resize((v.width*4,v.height*4),Image.Resampling.NEAREST);crops.append(v)
 cw=max(v.width for v in crops)+12;ch=max(v.height for v in crops)+20
 canvas=Image.new('RGB',(cw*min(3,len(crops)),ch*((len(crops)+2)//3)),'white');d=ImageDraw.Draw(canvas)
 for i,v in enumerate(crops):
  x0=i%3*cw;y0=i//3*ch;canvas.paste(v,(x0,y0+18));d.text((x0,y0),panels[i]['label'],fill='black')
 canvas.save(n+'-label-audit.jpg',quality=75)
 print(n,Path(n+'-label-audit.jpg').stat().st_size)
# Drafts, not frozen until visual overlay audit.
Path('inputs-draft.json').write_text(json.dumps(inputs,indent=2,ensure_ascii=False))
gold['inputs_sha256']=sha('inputs-draft.json')
Path('gold-draft.json').write_text(json.dumps(gold,indent=2,ensure_ascii=False))
print('figures',len(gold['figures']),'answerable',sum(f['answerable'] for f in gold['figures']),'answerable labels',sum(len(f['panels']) for f in gold['figures'] if f['answerable']))
