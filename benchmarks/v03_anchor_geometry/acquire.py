import re,html,json,hashlib,urllib.request,concurrent.futures
from pathlib import Path
from PIL import Image,ImageDraw
selection={'PMC10971788':[7,8],'PMC10146226':[2,9],'PMC11396139':[2,6],'PMC12194912':[3,9],'PMC12098843':[13],'PMC11313152':[8]}
rows=[]
for pmc,nums in selection.items():
 s=Path('sources/'+pmc+'.html').read_text();doi=re.search(r'<meta name="citation_doi" content="([^"]+)',s)[1]
 assert 'creativecommons.org/licenses/by/4.0' in s
 for m in re.finditer(r'<figure\b[^>]*id="([^"]+)"[^>]*>(.*?)</figure>',s,re.S):
  k=re.search(r'(\d+)$',m[1])
  if not k or int(k[1]) not in nums:continue
  n=int(k[1]);c=re.search(r'<figcaption[^>]*>(.*?)</figcaption>',m[2],re.S)
  imgs=re.findall(r'<img[^>]+src="([^"]+)"',m[2])
  if len(imgs)!=1:print('EXCLUDE MULTI-ASSET',pmc,n,len(imgs));continue
  cap=' '.join(html.unescape(re.sub('<[^>]*>','',c[1])).split())
  rows.append(dict(id=doi+'/Fig'+str(n),doi=doi,pmc=pmc,name=pmc+'-f'+str(n),figure_id=str(n),caption='Figure '+str(n)+'. '+cap,source_url=html.unescape(imgs[0]),article_url='https://pmc.ncbi.nlm.nih.gov/articles/'+pmc+'/',license='CC BY 4.0'))
def get(r):
 b=urllib.request.urlopen(r['source_url'],timeout=15).read();p=Path(r['name']+'.jpg');p.write_bytes(b)
 with Image.open(p) as im:
  v=im.convert('RGB');v.thumbnail((500,640));w,h=v.size;d=ImageDraw.Draw(v)
  for x in range(0,w,50):d.line((x,0,x,h),fill='#67c3ce');d.text((x,0),str(x),fill='cyan')
  for y in range(0,h,50):d.line((0,y,w,y),fill='#67c3ce');d.text((0,y),str(y),fill='cyan')
  v.save(r['name']+'-grid.jpg',quality=48,optimize=True)
  r.update(image=p.name,image_sha256=hashlib.sha256(b).hexdigest(),image_size=list(im.size),review_size=[w,h])
 return r
with concurrent.futures.ThreadPoolExecutor(max_workers=5) as e:rows=list(e.map(get,rows))
Path('sources.json').write_text(json.dumps(rows,indent=2,ensure_ascii=False))
for r in rows:print(r['name'],r['image_size'],r['review_size'],Path(r['name']+'-grid.jpg').stat().st_size,r['caption'])
