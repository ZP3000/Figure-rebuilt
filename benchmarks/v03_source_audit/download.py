import urllib.request,concurrent.futures, pathlib
urls={
'PMC6219606':['https://www.nature.com/articles/s41598-018-34851-4.pdf','https://pmc.ncbi.nlm.nih.gov/articles/PMC6219606/pdf/41598_2018_Article_34851.pdf'],
'PMC11395811':['https://mdpi-res.com/d_attachment/materials/materials-17-04218/article_deploy/materials-17-04218.pdf'],
'PMC12029452':['https://mdpi-res.com/d_attachment/molecules/molecules-30-01725/article_deploy/molecules-30-01725.pdf'],
'PMC11845027':['https://journals.plos.org/plosone/article/file?id=10.1371/journal.pone.0314277&type=printable'],
'PMC12843286':['https://mdpi-res.com/d_attachment/materials/materials-19-00389/article_deploy/materials-19-00389.pdf'],
'PMC12262880':['https://journals.plos.org/plosone/article/file?id=10.1371/journal.pone.0327351&type=printable']}
def get(item):
 id,us=item
 for u in us:
  try:
   r=urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=12); b=r.read()
   if b.startswith(b'%PDF'):
    pathlib.Path('pdfs/'+id+'.pdf').write_bytes(b);return id,len(b),u
   print(id,'not PDF',len(b),flush=True)
  except Exception as e:print(id,str(e),flush=True)
 return id,'failed'
with concurrent.futures.ThreadPoolExecutor(max_workers=6) as e:
 for x in e.map(get,urls.items()):print(x,flush=True)
