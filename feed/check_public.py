"""Refuse unusable or malformed output before replacing the live Pages feed."""
from pathlib import Path
import os,json,sys
from datetime import datetime
from urllib.parse import urlparse
import collector as c
import split

def check(data,previous):
    if data['version']!=1 or not isinstance(data['updates'],list) or not isinstance(data['jobs'],list):
        raise ValueError('Unsupported feed')
    if previous and datetime.fromisoformat(data['generated'])<=datetime.fromisoformat(previous['generated']):
        raise ValueError('Stale snapshot')
    health=data['health']
    current=data.get('checkedAt') or max(filter(None,health.values()),default=None)
    responded=sum(bool(v) and v==current for v in health.values())
    if not health or responded < len(health)*.5:
        raise ValueError('Fewer than half the sources responded')
    if not data['jobs'] or max(len(data['jobs']),len(data['updates']))>20000:
        raise ValueError('Invalid catalogue size')
    ids=set()
    for row in data['jobs']+data['updates']:
        if row.get('source') not in health or not isinstance(row.get('title'),str):
            raise ValueError('Missing source or title')
        org=row.get('org')
        if not isinstance(org,int) or not 0<=org<50 or (11<=org<47 and c.regional.REGIONS[org-11]['code']!=row.get('region')):
            raise ValueError('Unknown board or invalid region')
        for k in ('url','pdf','apply','portal','scheme','paperForm','noticeLink','syllabus','correction','lookup'):
            u=row.get(k)
            if not u:continue
            p=urlparse(u)
            if k=='apply' and row.get('region')=='MH' and row.get('portal')=='https://nagpur.gov.in/notice_category/recruitment/' and c.re.fullmatch(r'https://kotwalbharti\.in/[a-zA-Z]+',u):continue
            if p.scheme!='https' or p.netloc not in c.HOSTS|{'lssssb.ladakh.gov.in'} or any(ch.isspace() or ch==chr(92) for ch in u):
                raise ValueError('Unexpected destination for '+k)
    for j in data['jobs']:
        if j['id'] in ids or not j.get('pdf') or not j.get('portal'):raise ValueError('Invalid listing')
        if not all(isinstance(j.get(k),str) and len(j[k])<=4000 for k in ('criteria','ref','exam','title','id')) or j['level']!=0:
            raise ValueError('Invalid job details')
        if not j.get('indexOnly') and not j.get('apply'):raise ValueError('Missing application portal')
        if j.get('starts') and datetime.fromisoformat(j['starts'])>=datetime.fromisoformat(j['end']):raise ValueError('Invalid window')
        if j.get('noticeLink') and urlparse(j['noticeLink']).hostname!=urlparse(j['portal']).hostname:raise ValueError('Unexpected notice link')
        if len(j.get('readings',[]))>4 or any(len(r['text'])>300 or not 1<=r['page']<=5000 or r['origin'] not in ('text','ocr') or r['kind'] not in c.reader.FIELDS for r in j.get('readings',[])):
            raise ValueError('Invalid OCR evidence')
        ids.add(j['id'])
    if data['documents']['total'] and data['documents']['total']==data['documents']['incomplete']:
        raise ValueError('Document processing failed')
    return responded

if __name__=='__main__':
    raw=c.OUT.read_bytes()
    feed=json.loads(raw)
    age=(datetime.now(c.IST)-datetime.fromisoformat(feed['generated'])).total_seconds()
    if not -300<=age<=5400:raise ValueError('Stale snapshot')
    ok=check(feed,json.loads(Path(sys.argv[1]).read_bytes()) if len(sys.argv)>1 else None)
    reused=sum(map(bool,feed['health'].values()))-ok
    total=len(feed['health'])
    result=f"{len(feed['jobs'])} notices, {len(feed['updates'])} updates, {ok}/{total} current sources, {reused} reused, {total-ok-reused} unavailable, {feed['documents']['scans']} scan pages, {feed['documents']['incomplete']} incomplete documents"
    print(result)
    if ok<total or feed['documents']['incomplete']:print('::warning::'+result)
    if 'GITHUB_STEP_SUMMARY' in os.environ:
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as out:print(result,file=out)
    split.build(feed,'site')
    Path('site/privacy.html').write_bytes(Path(__file__).with_name('privacy.html').read_bytes())
    rebuilt=split.merge('site')
    for key in ['jobs','updates']:
        if sorted(rebuilt[key],key=lambda j:j['id'])!=sorted(feed[key],key=lambda j:j['id']):
            raise ValueError('Split feed mismatch')
    parts=json.loads(Path('site/index.json').read_bytes())['parts']
    if not 0<len(parts)<=200:raise ValueError('Invalid part count')
    for source in ('upsc','ssc','rrb','rbi','drdo','rac','iaf'):
        if feed['health'].get(source)!=feed.get('checkedAt'):
            print('::warning::No current check for '+source)
