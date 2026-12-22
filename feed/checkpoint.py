"""Commit changed public data only. Ignore check times and collection order."""
import json,sys
from pathlib import Path
import split
out=Path('feed/public/feed.json')
def content(d):
    return [[{k:v for k,v in r.items() if k!='seen'} for r in sorted(d[field],key=lambda r:r['id'])] for field in ('jobs','updates')]
if __name__=='__main__':
    old=json.loads(out.read_bytes())
    new=split.merge(sys.argv[1])
    if old["generated"]<new["generated"] and (old.get("health")!=new.get("health") or content(old)!=content(new)):
        out.write_text(json.dumps(new,ensure_ascii=False,indent=2)+'\n')
