"""Download exact frozen PMC assets and verify bytes; no detector or gold use."""
from pathlib import Path
import hashlib,json,urllib.request,sys
manifest=Path(sys.argv[1])
for row in json.loads(manifest.read_text())['figures']:
    path=manifest.parent/row['image']
    data=urllib.request.urlopen(row['source_url'],timeout=20).read() if not path.exists() else path.read_bytes()
    if hashlib.sha256(data).hexdigest()!=row['image_sha256']:
        raise ValueError('source image changed: '+row['id'])
    if not path.exists():path.write_bytes(data)
    print(row['id'], 'verified')
