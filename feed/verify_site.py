"""Verify the complete Pages feed before accepting a deployment or local seed."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen
import json, re, sys, tempfile
import split

def fetch(base, expected=None):
    def read(name):
        with urlopen(base.rstrip('/')+'/'+name, timeout=20) as response:
            return response.read(8_000_000)
    raw=read('index.json')
    if expected and sha256(raw).hexdigest()!=expected:
        raise ValueError('Deployment index differs from tested build')
    index=json.loads(raw)
    names=index['parts']
    if index['version']!=2 or not 0<len(names)<=200 or len(names)!=len(set(names)):
        raise ValueError('Invalid index')
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder)
        (root/'index.json').write_bytes(raw)
        (root/'parts').mkdir()
        def download(name):
            m=re.fullmatch(r'parts/[A-Z]{2}-\d{1,3}-([a-f0-9]{16})\.json',name)
            if not m:raise ValueError('Invalid part name')
            body=read(name)
            if sha256(body).hexdigest()[:16]!=m[1]:raise ValueError(name)
            (root/name).write_bytes(body)
        with ThreadPoolExecutor(5) as pool:list(pool.map(download,names))
        data=split.merge(root)
    legacy=json.loads(read('feed.json'))
    if legacy['generated']!=data['generated'] or legacy['version']!=1:
        raise ValueError('Inconsistent deployment')
    if expected:
        if read('privacy.html')!=Path(__file__).with_name('privacy.html').read_bytes():
            raise ValueError('Privacy page mismatch')
        age=(datetime.now(timezone.utc)-datetime.fromisoformat(data['generated'])).total_seconds()
        if not -300<=age<=7200:raise ValueError('Stale deployment')
    print('Verified',len(names),'parts,',len(data['jobs']),'jobs,',len(data['updates']),'updates')
    return data

if __name__=='__main__':
    data=fetch(sys.argv[1],sys.argv[2] if len(sys.argv)==3 else None)
    if len(sys.argv)==4 and sys.argv[2]=='--save':
        Path(sys.argv[3]).write_bytes(split.pack(data))
