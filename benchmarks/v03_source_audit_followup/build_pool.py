"""Combine candidate sources without accessing annotation data."""
from pathlib import Path
import json
from fusion_probe import project
root=Path(__file__).resolve().parents[1]
def load(name):return json.loads((root/name).read_text())
al={r['id']:r for r in load('alignment.json')}
pools={k:[] for k in al}
for r in load('highres_unassisted.json'):
    pools[r['id']]+=[dict(v,stage='native',bbox_jpeg=v['bbox_jpeg']) for v in r['candidates']]
for r in load('followup/scale_predictions.json'):
    pools[r['id']]+=[dict(v,stage='width_'+str(r['input_width']),bbox_jpeg=project(v['bbox_native'],al[r['id']])) for v in r['candidates']]
for r in load('followup/core_scale_predictions.json'):
    for s in r['runs']:
        pools[r['id']]+=[dict(v,stage='core_'+str(s['target_core_width']),bbox_jpeg=project(v['bbox_native'],al[r['id']])) for v in s['candidates']]
for r in load('followup/region_ocr_predictions.json'):
    pools[r['id']]+=[dict(v,stage='region_ocr',bbox_jpeg=project(v['bbox_native'],al[r['id']])) for v in r['candidates']]
(root/'followup/combined_candidate_pool.json').write_text(json.dumps(pools,indent=2))
