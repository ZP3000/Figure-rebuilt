"""Combine the two visually audited sets; never replace frozen gold."""
from pathlib import Path
import sys,json,gzip
root=Path(__file__).resolve().parents[1]
dev=root.parent/'Figure-rebuilt-modular'
sys.path.insert(0,str(dev/'skills/figure-rebuilt/scripts'))
from panel_geometry import box_iou
a=json.loads((root/'audit_scored.json').read_text())+json.loads((root/'glyph_audit_remaining.json').read_text())
base=json.loads(gzip.decompress((dev/'benchmarks/v03_modular_checkpoint/r2-predictions.json.gz').read_bytes()))
low={r['id']:r['result']['ocr_evidence']['candidates'] for r in base['figures']}
high={r['id']:r['candidates'] for r in json.loads((root/'highres_unassisted.json').read_text())}
for r in a:
    b=r['tight_visible_ink_bbox'];o=r['old_reference_bbox']
    r['old_ref_iou']=box_iou(b,o);r['search_iou']=box_iou(b,r['search_bbox'])
    for key,cs,bk in [('jpeg',low[r['id']],'bbox_px'),('pdf',high[r['id']],'bbox_jpeg')]:
        cs=[v[bk] for v in cs if v['label']==r['label']]
        r[key+'_identity']=bool(cs)
        r[key+'_old_iou']=max([box_iou(o,v) for v in cs]or[0])
        r[key+'_tight_iou']=max([box_iou(b,v) for v in cs]or[0])
    assert b[2]>b[0] and b[3]>b[1]
assert len(a)==len({(r['id'],r['label']) for r in a})==44
(root/'followup/glyph_reference_diagnostic.json').write_text(json.dumps(a,indent=2))
