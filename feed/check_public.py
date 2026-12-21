"""Refuse unusable or malformed output before replacing the live Pages feed."""
from pathlib import Path
import os,json,sys
from datetime import datetime
from urllib.parse import urlparse
import collector as c

def check(data,previous):
    if data['version']!=1 or not isinstance(data['updates'],list) or not isinstance(data['jobs'],list):
        raise ValueError('Unsupported feed')
    if datetime.fromisoformat(data['generated'])<=datetime.fromisoformat(previous['generated']):
        raise ValueError('Stale snapshot')
    health=data['health']
    if not health or sum(map(bool,health.values())) < len(health)*.5:
        raise ValueError('Fewer than half the sources responded')
    ids=set()
    for row in data['jobs']+data['updates']:
        if row.get('source') not in health or not isinstance(row.get('title'),str):
            raise ValueError('Missing source or title')
        for k in ('url','pdf','apply','portal','scheme','paperForm','noticeLink','syllabus','correction','lookup'):
            u=row.get(k)
            if not u:continue
            p=urlparse(u)
            if k=='apply' and row.get('region')=='MH' and row.get('portal')=='https://nagpur.gov.in/notice_category/recruitment/' and c.re.fullmatch(r'https://kotwalbharti\.in/[a-zA-Z]+',u):continue
            if p.scheme!='https' or p.netloc not in c.HOSTS|{'lssssb.ladakh.gov.in'} or any(ch.isspace() or ch==chr(92) for ch in u):
                raise ValueError('Unexpected destination for '+k)
    for j in data['jobs']:
        if j['id'] in ids or not j.get('pdf') or not j.get('portal'):raise ValueError('Invalid listing')
        ids.add(j['id'])
    if data['documents']['total'] and data['documents']['total']==data['documents']['incomplete']:
        raise ValueError('Document processing failed')
    return sum(map(bool,health.values()))

if __name__=='__main__':
    raw=c.OUT.read_bytes()
    feed=json.loads(raw)
    ok=check(feed,json.loads(Path(sys.argv[1]).read_bytes()))
    total=len(feed['health'])
    result=f"{len(feed['jobs'])} notices, {len(feed['updates'])} updates, {ok}/{total} sources, {feed['documents']['scans']} scan pages, {feed['documents']['incomplete']} incomplete documents"
    print(result)
    if ok<total or feed['documents']['incomplete']:print('::warning::'+result)
    if 'GITHUB_STEP_SUMMARY' in os.environ:
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as out:print(result,file=out)
    Path('site').mkdir(exist_ok=True)
    Path('site/feed.json').write_bytes(raw)
