"""Sensitivity to reference-edge perturbations (not a new acceptance metric)."""
from pathlib import Path
import sys,json,itertools
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root.parent/'Figure-rebuilt-modular/skills/figure-rebuilt/scripts'))
from panel_geometry import box_iou
g=json.loads((root/'followup/glyph_reference_diagnostic.json').read_text())
p=json.loads((root/'followup/fusion_predictions.json').read_text())
out=[]
for r in g:
    q=p[r['id']]['labels'][r['label']]
    if q['priority'] is None:continue
    b=q['groups'][q['priority']]['representative']['bbox_jpeg'];t=r['tight_visible_ink_bbox']
    vals=[]
    for d in itertools.product((-1,0,1),repeat=4):
        v=[x+y for x,y in zip(t,d)]
        if v[2]>v[0] and v[3]>v[1]:vals.append(box_iou(b,v))
    out.append({'id':r['id'],'label':r['label'],'iou':box_iou(b,t),
                'minimum_with_independent_1px_edge_perturbation':min(vals),'maximum':max(vals)})
(root/'followup/perturbation_scores.json').write_text(json.dumps(out,indent=2))
print('All perturbations pass:',sum(r['minimum_with_independent_1px_edge_perturbation']>=.5 for r in out),'/',len(out))
