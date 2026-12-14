"""Fixed-scale candidate discovery experiment, not accepted-panel inference.

No reference geometry/labels read until separate scoring. Caption label set
is the same as frozen detector; all scale transforms are recorded.
"""
from pathlib import Path
import sys,json,hashlib,math
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
root=Path(__file__).resolve().parents[1]
dev=root.parent/'Figure-rebuilt-modular'
sys.path.insert(0,str(dev/'skills/figure-rebuilt/scripts'))
from caption_compiler import compile_caption
from panel_geometry import region_proposals
from panel_labels import detect_labels
WIDTHS=(640,960)
def infer(job):
 f,a,width=job
 path=root/(f['name']+'-pdf.png')
 assert hashlib.sha256(path.read_bytes()).hexdigest()==a['pdf_crop_sha256']
 with Image.open(path) as source:
  W,H=source.size
  size=(width,max(1,round(H*width/W)))
  im=source.convert('RGB').resize(size,Image.Resampling.LANCZOS)
  result=detect_labels(im,set(compile_caption(f['caption'])['expected_labels']),region_proposals(im),local_budget=12)
  def back(b):return [b[0]*W/size[0],b[1]*H/size[1],b[2]*W/size[0],b[3]*H/size[1]]
  out=[dict(v,bbox_native=back(v['bbox_px']),input_width=width) for v in result['candidates']]
  print(f['name'],width,len(out),flush=True)
  return dict(id=f['id'],name=f['name'],input_width=width,input_size=size,native_size=[W,H],candidates=out,detection=result)
if __name__=='__main__':
 fs=json.loads((root.parent/'blind-v03-r2/inputs.json').read_text())['figures']
 align={r['id']:r for r in json.loads((root/'alignment.json').read_text())}
 jobs=[(f,align[f['id']],w) for f in fs for w in WIDTHS]
 with ThreadPoolExecutor(max_workers=4) as e:out=list(e.map(infer,jobs))
 (root/'followup/scale_predictions.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
