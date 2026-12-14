import json,hashlib,math
from pathlib import Path
import pdfplumber,cv2,numpy as np
from PIL import Image
root=Path(__file__).resolve().parent
old=root.parent/'blind-v03-r2'
manifest=json.loads((old/'inputs.json').read_text());gold=json.loads((old/'gold.json').read_text())
# Visually verify image object selection against corresponding original JPEG.
spec={'PMC6219606-f4':(4,0),'PMC6219606-f5':(5,0),'PMC6219606-f7':(6,0),'PMC6219606-f8':(7,0),'PMC6219606-f9':(8,0),'PMC11395811-f7':(9,0),'PMC11395811-f8':(10,0),'PMC12029452-f5':(7,(130,273)),'PMC12029452-f10':(11,(474,629)),'PMC11845027-f6':(10,0),'PMC11845027-f9':(16,0),'PMC11845027-f13':(19,1),'PMC11845027-f14':(20,0),'PMC12843286-f10':(11,2),'PMC12262880-f19':(21,0)}
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
rows=[]
for f,g in zip(manifest['figures'],gold['figures']):
 n=f['name']; page,sel=spec[n];pdf=root/'pdfs'/(f['pmc']+'.pdf')
 with pdfplumber.open(pdf) as d:
  p=d.pages[page-1]
  objs=[p.images[sel]] if isinstance(sel,int) else [o for o in p.images if o['top']>=sel[0] and o['bottom']<=sel[1]]
  b=[min(o['x0'] for o in objs),min(o['top'] for o in objs),max(o['x1'] for o in objs),max(o['bottom'] for o in objs)]
  # Native pixel density is known from PDF image objects; render at least
  # 300 dpi, 600 for high-density strips. No assumption that upsampling
  # creates additional source information.
  native=max(o['srcsize'][0]/o['width']*72 for o in objs)
  dpi=600 if native>400 else 300
  crop=p.crop(tuple(b));im=crop.to_image(resolution=dpi,antialias=True).original.convert('RGB')
  out=root/(n+'-pdf.png');im.save(out)
  chars=[{k:c[k] for k in ['text','x0','top','x1','bottom']} for c in crop.chars]
  jpeg=Image.open(old/f['image']).convert('RGB')
  a=np.asarray(jpeg.convert('L')).astype('float32')/255
  r=np.asarray(im.convert('L').resize(jpeg.size,Image.Resampling.LANCZOS)).astype('float32')/255
  # Warp maps JPEG coordinates to resized PDF coordinates. ECC uses
  # image pixels only, independent of labels/gold. Restrict small affine.
  warp=np.eye(2,3,dtype='float32');cc=float(np.corrcoef(a.ravel(),r.ravel())[0,1])
  try:
   ecc,warp=cv2.findTransformECC(a,r,warp,cv2.MOTION_AFFINE,(cv2.TERM_CRITERIA_EPS|cv2.TERM_CRITERIA_COUNT,100,1e-6),None,5)
  except cv2.error:ecc=None
  warped=cv2.warpAffine(r,warp,jpeg.size,flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP,borderMode=cv2.BORDER_REPLICATE)
  after=float(np.corrcoef(a.ravel(),warped.ravel())[0,1])
  valid=bool(after>.9 and np.max(np.abs(warp[:,:2]-np.eye(2)))<.05 and np.max(np.abs(warp[:,2]))<.05*min(jpeg.size))
  row=dict(name=n,id=f['id'],page=page,pdf_sha256=sha(pdf),pdf_bbox_pt=b,objects=len(objs),native_dpi=round(native,1),render_dpi=dpi,pdf_size=list(im.size),jpeg_size=list(jpeg.size),jpeg_sha256=sha(old/f['image']),pdf_crop_sha256=sha(out),native_chars=chars,correlation_before=cc,correlation_after=after,warp=warp.tolist(),alignment_verified=valid)
  rows.append(row)
  print(n,'native',round(native),'render',im.size,'chars',len(chars),'corr',round(cc,3),round(after,3),'valid',valid,flush=True)
(root/'alignment.json').write_text(json.dumps(rows,indent=2))
