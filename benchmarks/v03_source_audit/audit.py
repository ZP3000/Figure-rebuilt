from pathlib import Path
import json,cv2,numpy as np
from PIL import Image,ImageDraw
from local_compare import matrices
root=Path(__file__).resolve().parent
a={r['id']:r for r in json.loads((root/'alignment.json').read_text())}
rows=json.loads((root/'local_results.json').read_text())
# Manual rectangles from the magnified, registered PDF image. Relative
# to the diagnostic window, deliberately exclude adjacent age, frame and
# text. Threshold is used only to refine the human-selected ink boundary.
regions={
'PMC6219606-f9':('dark',{'a':[4,0,28,17],'b':[10,21,34,44],'c':[2,18,28,38]}),
'PMC12029452-f10':('white',{'a':[11,8,22,19],'b':[11,8,22,19],'c':[10,8,22,19],'d':[11,8,22,19],'e':[11,8,22,19],'f':[10,8,20,19]}),
'PMC11395811-f8':('red',{'a':[7,10,19,21],'b':[7,10,19,21],'c':[6,7,18,19]}),
'PMC12843286-f10':('dark',{'a':[14,10,26,20],'b':[12,10,25,20],'c':[13,10,25,20],'d':[11,9,24,19]}),
'PMC6219606-f7':('dark',{'a':[3,5,17,16],'b':[6,0,22,15],'c':[1,9,14,20],'d':[6,4,21,19]})}
audit=[]
for r in rows:
 if r['name'] not in regions:continue
 color,rr=regions[r['name']];rough=rr[r['label']]
 im=Image.open(root/(r['name']+'-pdf.png')).convert('RGB');m,_=matrices(a[r['id']]);q=r['search_bbox_jpeg'];S=8
 M=m.copy();M[:,2]+=m[:,:2]@np.array(q[:2]);M[:,:2]/=S
 v=cv2.warpAffine(np.asarray(im),M,((q[2]-q[0])*S,(q[3]-q[1])*S),flags=cv2.INTER_CUBIC|cv2.WARP_INVERSE_MAP,borderMode=cv2.BORDER_REPLICATE)
 x,y,z,t=[k*S for k in rough];sub=v[y:t,x:z].astype('int16')
 if color=='dark':mask=sub.mean(axis=2)<128
 elif color=='white':mask=sub.mean(axis=2)>205
 else:mask=(sub[:,:,0]-sub[:,:,1]>45)&(sub[:,:,0]-sub[:,:,2]>45)
 yy,xx=np.where(mask)
 if not len(xx):raise ValueError(r['name']+r['label'])
 b=[q[0]+(x+xx.min())/S,q[1]+(y+yy.min())/S,q[0]+(x+xx.max()+1)/S,q[1]+(y+yy.max()+1)/S]
 item=dict(id=r['id'],name=r['name'],label=r['label'],old_reference_bbox=r['reference_bbox'],search_bbox=q,
    manually_selected_rough_bbox=[q[0]+rough[0],q[1]+rough[1],q[0]+rough[2],q[1]+rough[3]],
    tight_visible_ink_bbox=b,threshold=color,annotation_status='single_reviewer_diagnostic_not_replacement_gold')
 audit.append(item)
 # overlay new ink green, old reference red, diagnostic window edge implicit
 p=Image.fromarray(v);d=ImageDraw.Draw(p)
 for box,col in [(r['reference_bbox'],'red'),(b,'lime')]:
  d.rectangle([(box[0]-q[0])*S,(box[1]-q[1])*S,(box[2]-q[0])*S,(box[3]-q[1])*S],outline=col,width=2)
 p.save(root/f"{r['name']}-{r['label']}-audit-overlay.png")
(root/'glyph_audit.json').write_text(json.dumps(audit,indent=2))
for name in regions:
 print(name,[(r['label'],[round(x,2) for x in r['tight_visible_ink_bbox']]) for r in audit if r['name']==name])
