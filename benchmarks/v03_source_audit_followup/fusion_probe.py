"""Conservative review-priority fusion, NOT scientific acceptance.

Input candidate boxes share one coordinate frame. Preserve every observation,
never count repeated transformations of one image as independent evidence.
"""
from pathlib import Path
import sys,json
import numpy as np,cv2
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent/'Figure-rebuilt-modular/skills/figure-rebuilt/scripts'))
from panel_geometry import box_iou

def clusters(candidates):
    groups=[]
    for v in sorted(candidates,key=lambda x:(x['bbox_jpeg'][0],x['bbox_jpeg'][1],x['bbox_jpeg'][2],x['bbox_jpeg'][3],x.get('stage',''))):
        possible=[g for g in groups if all(box_iou(v['bbox_jpeg'],x['bbox_jpeg'])>=.30 for x in g)]
        if len(possible)==1:possible[0].append(v)
        else:groups.append([v])
    return groups

def supported(v):
    return (v.get('kind') in ('explicit','attached') and (v.get('confidence') or 0)>=65
            or v.get('source')=='coherent_local_glyph_templates')

def representative(group):
    c=[v for v in group if supported(v)] or group
    # Medoid is an actual observed rectangle, not a synthesized box.
    return max(c,key=lambda v:sum(box_iou(v['bbox_jpeg'],x['bbox_jpeg']) for x in c))

def fuse(expected,candidates):
    out={}
    for label in sorted(expected):
        groups=clusters([v for v in candidates if v['label']==label])
        evidence=[dict(observations=g,representative=representative(g),
                    supported=any(supported(v) for v in g)) for g in groups]
        strong=[i for i,g in enumerate(evidence) if g['supported']]
        # Do not prefer a single-letter OCR guess even if its confidence
        # is high. Explicit duplicate and template conflicts remain visible.
        priority=strong[0] if len(strong)==1 else None
        if priority is not None:
            ambiguous=[g for j,g in enumerate(evidence) if j!=priority and any(v.get('kind') in ('explicit','attached') for v in g['observations'])]
            if ambiguous:priority=None
        out[label]=dict(groups=evidence,priority=priority,status='review_priority' if priority is not None else 'unresolved')
    # Different labels cannot occupy the same physical region.
    conflicts=[]
    for i,a in enumerate(sorted(out)):
        for b in sorted(out)[i+1:]:
            x,y=out[a],out[b]
            if x['priority'] is None or y['priority'] is None:continue
            bx=x['groups'][x['priority']]['representative']['bbox_jpeg']
            by=y['groups'][y['priority']]['representative']['bbox_jpeg']
            if box_iou(bx,by)>.30:conflicts.append([a,b])
    for a,b in conflicts:
        for label in (a,b):out[label].update(priority=None,status='cross_identity_conflict')
    return dict(labels=out,cross_identity_conflicts=conflicts,downstream_eligible=False,status='review_required')

def project(b,r):
    m=np.diag([r['pdf_size'][0]/r['jpeg_size'][0],r['pdf_size'][1]/r['jpeg_size'][1]])@np.array(r['warp'])
    n=cv2.invertAffineTransform(m)
    q=np.array([[b[0],b[1],1],[b[2],b[1],1],[b[0],b[3],1],[b[2],b[3],1]])@n.T
    return [float(q[:,0].min()),float(q[:,1].min()),float(q[:,0].max()),float(q[:,1].max())]

if __name__=='__main__':
    from caption_compiler import compile_caption
    al={r['id']:r for r in json.loads((ROOT/'alignment.json').read_text())}
    fs=json.loads((ROOT.parent/'blind-v03-r2/inputs.json').read_text())['figures']
    pools=json.loads((ROOT/'followup/combined_candidate_pool.json').read_text())
    for r in json.loads((ROOT/'followup/component_predictions.json').read_text()):
        pools[r['id']]+=[dict(v,stage='component_ocr',bbox_jpeg=project(v['bbox_native'],al[r['id']])) for v in r['candidates']]
    outputs={f['id']:fuse(set(compile_caption(f['caption'])['expected_labels']),pools[f['id']]) for f in fs}
    (ROOT/'followup/fusion_predictions.json').write_text(json.dumps(outputs,indent=2))
    # Reference only after candidate fusion result is saved.
    gold=json.loads((ROOT/'followup/glyph_reference_diagnostic.json').read_text())
    scores=[]
    for t in gold:
        r=outputs[t['id']]['labels'][t['label']]
        g=r['groups'];p=r['priority']
        best=max([box_iou(t['tight_visible_ink_bbox'],v['bbox_jpeg']) for x in g for v in x['observations']]or[0])
        chosen=box_iou(t['tight_visible_ink_bbox'],g[p]['representative']['bbox_jpeg']) if p is not None else None
        scores.append(dict(id=t['id'],label=t['label'],candidate_best_iou=best,priority_iou=chosen,groups=len(g),supported_groups=sum(x['supported'] for x in g)))
    (ROOT/'followup/fusion_scores.json').write_text(json.dumps(scores,indent=2))
    print('all candidate spatial',sum(r['candidate_best_iou']>=.5 for r in scores))
    print('review-priority correct',sum(r['priority_iou'] is not None and r['priority_iou']>=.5 for r in scores),
          'incorrect',sum(r['priority_iou'] is not None and r['priority_iou']<.5 for r in scores),
          'unresolved',sum(r['priority_iou'] is None for r in scores))
    print('all labels spatial in figure',sum(all(r['candidate_best_iou']>=.5 for r in scores if r['id']==id) for id in set(r['id'] for r in scores)))
    print('all correct review priorities in figure',sum(all(r['priority_iou'] is not None and r['priority_iou']>=.5 for r in scores if r['id']==id) for id in set(r['id'] for r in scores)))
    for r in scores:
        if r['priority_iou'] is None or r['priority_iou']<.5:print('unresolved/incorrect',r)
