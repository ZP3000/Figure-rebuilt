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
'PMC6219606-f4':('dark',{'a':[1,0,17,13],'b':[8,0,23,14],'c':[3,5,20,19],'d':[7,7,23,20]}),
'PMC6219606-f5':('dark',{'a':[0,1,14,13],'b':[3,0,16,13]}),
'PMC6219606-f8':('dark',{'a':[0,0,26,19],'b':[1,3,26,30],'c':[1,11,25,31]}),
'PMC11395811-f7':('red',{'a':[8,4,22,17],'b':[7,4,22,17],'c':[8,9,23,21],'d':[8,5,24,19]}),
'PMC11845027-f6':('dark',{'a':[15,6,49,27],'b':[14,6,49,27]}),
'PMC11845027-f9':('dark',{'a':[0,8,22,31],'b':[11,8,36,31],'c':[11,6,37,28]}),
'PMC11845027-f13':('dark',{'a':[12,7,36,29],'b':[11,7,34,29],'c':[11,9,35,30],'d':[11,8,36,30]}),
'PMC11845027-f14':('dark',{'a':[15,10,38,30],'b':[10,10,34,30]})}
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
 p.save(root/f"{r['name']}-{r['label']}-audit-v2-overlay.png")
(root/'glyph_audit_remaining.json').write_text(json.dumps(audit,indent=2))
for name in regions:
 print(name,[(r['label'],[round(x,2) for x in r['tight_visible_ink_bbox']]) for r in audit if r['name']==name])
