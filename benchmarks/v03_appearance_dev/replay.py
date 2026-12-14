"""Replay the already-seen R3 development corpus; no new holdout claim."""
import argparse,json,sys,hashlib
from pathlib import Path
from PIL import Image
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'skills/figure-rebuilt/scripts'))
from panel_appearance_labels import review_appearance_aware
from panel_geometry import region_proposals,box_iou
from caption_compiler import compile_caption
def run(root,output,score_output):
    fs=json.loads((root/'inputs.json').read_text())['figures']
    base={r['id']:r['result']['ocr_evidence'] for r in json.loads((root/'baseline-predictions.json').read_text())['figures']}
    scale={r['id']:r['result']['ocr_evidence'] for r in json.loads((root/'scale-predictions.json').read_text())['figures']}
    rows=[]
    for f in fs:
        path=root/f['image']
        if hashlib.sha256(path.read_bytes()).hexdigest()!=f['image_sha256']:raise ValueError('image changed')
        with Image.open(path) as im:
            r=review_appearance_aware(im,set(compile_caption(f['caption'])['expected_labels']),region_proposals(im),base[f['id']],scale[f['id']])
        rows.append(dict(id=f['id'],**r))
        print(f['id'],r['strategy'],len(r['priorities']),flush=True)
    with output.open('x') as o:json.dump(rows,o,indent=2)
    # Only score after prediction evidence is saved.
    gold=json.loads((root/'gold.json').read_text());p={r['id']:r for r in rows};scores=[]
    for f in gold['figures']:
        if not f['answerable']:continue
        r=p[f['id']]
        for t in f['panels']:
            cs=[v for v in r['priorities'] if v['label']==t['label']]
            scores.append(dict(id=f['id'],label=t['label'],priority_count=len(cs),
                priority_iou=max([box_iou(v['bbox_px'],t['label_bbox_px']) for v in cs]or[0.]),
                pool_iou=max([box_iou(v['bbox_px'],t['label_bbox_px']) for v in r['pool'] if v['label']==t['label']]or[0.])))
    result=dict(labels=len(scores),spatial_priorities=sum(s['priority_iou']>=.5 for s in scores),
                incorrect_priorities=sum(bool(s['priority_count']) and s['priority_iou']<.5 for s in scores),
                unresolved=sum(not s['priority_count'] for s in scores),min_iou=min(s['priority_iou'] for s in scores),
                all_review_only=all(r['status']=='review_required' and not r['downstream_eligible'] for r in rows),rows=scores)
    with score_output.open('x') as o:json.dump(result,o,indent=2)
    print({k:v for k,v in result.items() if k!='rows'})
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('corpus',type=Path);p.add_argument('output',type=Path);p.add_argument('score',type=Path)
    a=p.parse_args();run(a.corpus,a.output,a.score)
