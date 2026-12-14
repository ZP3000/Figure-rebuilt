"""Retrieve the exact CC BY figure assets referenced by the frozen manifest."""
from pathlib import Path
import json,hashlib,sys,urllib.request
manifest=Path(sys.argv[1])
for f in json.loads(manifest.read_text())['figures']:
    p=manifest.parent/f['image']
    b=p.read_bytes() if p.exists() else urllib.request.urlopen(f['source_url'],timeout=20).read()
    if hashlib.sha256(b).hexdigest()!=f['image_sha256']:raise ValueError('image mismatch: '+f['id'])
    if not p.exists():p.write_bytes(b)
    print(f['id'],'verified')
