"""Bounded discovery from official links and local progress reporting."""
import os, re, json, time
from datetime import datetime,timedelta
from pathlib import Path
from urllib.parse import urlparse
from contextlib import contextmanager

ROOT=Path(__file__).resolve().parent
CACHE=ROOT/'.cache'
def status(stage,done=0,total=0,failed=0):
    if not os.environ.get('YI_RUN'):return
    dest=CACHE/'progress.json'
    tmp=dest.with_suffix('.tmp')
    tmp.write_text(json.dumps(dict(stage=stage,done=done,total=total,failed=failed,
                                   updated=int(time.time()*1000),pid=os.getpid())))
    tmp.replace(dest)

@contextmanager
def session():
    import fcntl
    CACHE.mkdir(exist_ok=True)
    with (CACHE/'run.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise SystemExit('Another refresh is running')
        os.environ['YI_RUN']='1'
        status('boards')
        try:yield
        except BaseException:
            status('failed')
            raise
        finally:os.environ.pop('YI_RUN',None)

def annual(url, today):
    if 'apsc.nic.in/advt_' not in url:return [url]
    return [re.sub(r'advt_\d{4}',f'advt_{y}',url) for y in
            ([today.year,today.year-1] if today.month<=2 else [today.year])]

def candidates(c,url,soup,next_page=False):
    """Follow visible same-site links only. Never construct application paths."""
    host=urlparse(url).hostname
    for a in soup.select('a[href]'):
        try:dest=c.link(url,a['href']).split('#')[0]
        except ValueError:continue
        p=urlparse(dest)
        if p.hostname!=host or dest==url or p.path.lower().endswith(('.pdf','.doc','.zip')):continue
        text=c.clean(a.get_text(' ',strip=True))
        if next_page:
            if not ('next' in (a.get('rel') or []) or 'next' in a.get('class',[]) or re.fullmatch(r'next\s*[»›→]*',text,re.I)):continue
            if p.path.split('/page/')[0].rstrip('/')!=urlparse(url).path.split('/page/')[0].rstrip('/'):continue
        elif not (re.fullmatch(r'(recruitments?|recruitment notices?|vacancies|भर्ती)',text,re.I)
                  and re.search('recruit|vacanc',p.path,re.I)):continue
        yield dest

def district(url):
    return any(key in url for key in ('notice_category','notice-category','odisha.gov.in','/recruitment/')) and 'psc.uk.gov.in' not in url

def read_index(c,read,reg,org,seed):
    pages=annual(seed,c.NOW.date())
    if reg['code']=='AS' and 'apsc.nic.in/advt_' in seed:
        try:
            home='https://apsc.nic.in/'
            ad=next(a for a in c.page(home).select('a[href]') if
                    re.fullmatch(r'Recruitment Advertisements?',c.clean(a.text),re.I))
            official=c.link(home,ad['href']).split('#')[0]
            if urlparse(official).hostname==urlparse(seed).hostname:
                pages=list(dict.fromkeys([official,*pages]))[:3]
        except Exception:pass
    posts=[];news=[];ok=0
    for url in pages:
        try:
            soup=c.page(url)
            js,ns=read(c,reg,org,url,soup)
        except Exception:
            if not district(seed):continue
            # Recover a moved district index from its own landing page.
            root='https://'+urlparse(seed).hostname+'/'
            moved=next((x for x in candidates(c,root,c.page(root)) if x!=seed),None)
            if not moved:continue
            url=moved
            soup=c.page(url)
            js,ns=read(c,reg,org,url,soup)
        ok+=1
        posts.extend(js);news.extend(ns)
        if not district(seed):continue
        visited={url}
        for _ in range(10):
            nxt=next((d for d in candidates(c,url,soup,True) if d not in visited),None)
            if not nxt:break
            visited.add(nxt)
            try:
                soup=c.page(nxt)
                js,ns=read(c,reg,org,nxt,soup)
            except Exception:break
            posts.extend(js);news.extend(ns)
            if not js and not ns:break
            url=nxt
    if not ok:raise ValueError('no current index')
    return posts,news

def trim(c,data):
    now=c.datetime.now(c.IST)
    data['jobs']=[j for j in data['jobs'] if datetime.fromisoformat(j['end'])>now]
    cutoff=(now.date()-timedelta(days=90)).isoformat()
    data['updates']=[n for n in data['updates'] if
        (not n['date'] and data['health'].get(n['source'])) or cutoff<=n['date']<=now.date().isoformat()][:20000]
    if len(data['jobs'])>20000 or len(json.dumps(data,ensure_ascii=False))>24_000_000:
        raise ValueError('Feed exceeds client capacity')
