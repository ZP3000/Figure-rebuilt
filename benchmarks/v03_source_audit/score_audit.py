"""Rescore the unchanged 51463ad prediction against diagnostic glyph boxes."""
from pathlib import Path
import json,gzip,sys,statistics
root=Path(__file__).resolve().parent
dev=root.parent/'Figure-rebuilt-modular'
sys.path.insert(0,str(dev/'skills/figure-rebuilt/scripts'))
from panel_geometry import box_iou
base=json.loads(gzip.decompress((dev/'benchmarks/v03_modular_checkpoint/r2-predictions.json.gz').read_bytes()))
local=json.loads((root/'local_results.json').read_text())
aud=json.loads((root/'glyph_audit.json').read_text())
p={r['id']:r['result']['ocr_evidence']['candidates'] for r in base['figures']}
l={(r['id'],r['label']):r for r in local}
for r in aud:
 b=r['tight_visible_ink_bbox'];o=r['old_reference_bbox'];q=r['search_bbox'];x=l[r['id'],r['label']]
 c=[v['bbox_px'] for v in p[r['id']] if v['label']==r['label']]
 r.update(old_ref_iou=box_iou(b,o),search_iou=box_iou(b,q),baseline_identity=bool(c),
          baseline_old_iou=max([box_iou(o,v) for v in c]or[0]),
          baseline_tight_iou=max([box_iou(b,v) for v in c]or[0]))
 for k in ('low','high'):
  hits=[v['bbox_jpeg'] for v in x[k] if v['label']==r['label'] and v['confidence']>=35]
  r[k+'_tight_iou']=max([box_iou(b,v) for v in hits]or[0]);r[k+'_old_iou']=x[k+'_best_iou']
(root/'audit_scored.json').write_text(json.dumps(aud,indent=2))
print('n',len(aud),'median',statistics.median(r['old_ref_iou'] for r in aud))
for k in ('baseline','low','high'):
 print(k,'old',sum(r[k+'_old_iou']>=.5 for r in aud),'tight',sum(r[k+'_tight_iou']>=.5 for r in aud))
