"""Public regional indexes. Display-window dates are not application deadlines."""
import concurrent.futures as cf
import json, crawl
import re
from datetime import datetime,timedelta
from pathlib import Path
from urllib.parse import urlparse

REGIONS=json.loads(Path(__file__).with_name('regions.json').read_text())
EXTERNAL={'cdn.s3waas.gov.in','cdnbbsr.s3waas.gov.in','apscrecruitment.in','spscrecruitment.sikkim.gov.in'}
HOSTS={urlparse(x).hostname for r in REGIONS for x in [r['board'],*r['pages']]}|EXTERNAL
OPEN=re.compile(r'\b(?:applications? (?:are )?invited|invites applications|recruitment (?:notification|notice|of|for|to)|advertisement (?:for|of|notice)|re-advertisement|filling up|fill up the post|new posts|kotwal|vacant post)',re.I)
BLOCK=re.compile(r'cancell|corrigend|postpon|result|list of|interview|objection|counsel|short.?list|merit|selection list|select list|waiting list|answer key|written test|reserve list|verification|admit card|competition|extension|exam schedule|revised|panel for|withdraw',re.I)

def dateval(s):
    match=re.search(r'\b(\d\d)[./-](\d\d)[./-](20\d\d)\b',s)
    if match:
        try: return datetime.strptime('-'.join(match.groups()),'%d-%m-%Y').date()
        except ValueError: pass

def read(c,reg,org,url,soup=None):
    if soup is None:soup=c.page(url)
    if not soup.title and len(soup.get_text(strip=True))<200: raise ValueError('missing page')
    code=reg['code']
    today=c.NOW.date()
    posts=[]; news=[]
    def add(title,path,day=None):
        if not title or (day and (day>today or (today-day).days>90)):return
        try: dest=c.link(url,path)
        except ValueError:return
        if urlparse(dest).hostname not in {urlparse(url).hostname,*EXTERNAL}:return
        item=c.notice(org,title,dest,day.isoformat() if day else '')
        item['region']=code
        news.append(item)
        return dest
    def listing(title,dest,ref,start,end,desc):
        if not dest or not start or not end or not start<=today<=end:return
        j=c.job(org,title[:245],ref,datetime.combine(end+timedelta(days=1),datetime.min.time(),tzinfo=c.IST),dest,url,url,c.uid(code+dest+title))
        j.update(region=code,day=start.isoformat(),dateOnly=True,indexOnly=True,
                 criteria='Check the original notice for qualifications, age and local rules.|योग्यता, आयु और स्थानीय शर्तों के लिए मूल विज्ञापन देखें।')
        if desc and desc!=title and not re.search('https?://',desc):j['extra']=desc[:320]+('…' if len(desc)>320 else '')
        posts.append(j)
        return j
    rows=soup.select('tr:has(td)')
    if crawl.district(url) or any(crawl.district(u) for u in reg.get('pages',[]) if urlparse(u).hostname==urlparse(url).hostname):
        if not rows and not re.search(r'no notice|no record|no data|no recruitment|no .*matched|no .*found',soup.get_text(' ',strip=True),re.I):
            raise ValueError('unknown district layout')
        for row in rows:
            td=row.select('td')
            if len(td)<5:continue
            title,desc,start,end,_=[c.clean(t.get_text(' ',strip=True)) for t in td[-5:]]
            a=next((a for a in td[-1].select('a[href]') if '.pdf' in a['href'].lower()),None)
            if not a or not dateval(start) or 'drama competition' in title.lower():continue
            if len(title)<28 and desc:title=c.clean(title+' '+desc)
            dest=add(title,a['href'],dateval(start))
            context=title+' '+desc
            if OPEN.search(context) and not BLOCK.search(context):
                j=listing(title,dest,urlparse(url).hostname.split('.')[0].title(),dateval(start),dateval(end),desc)
                if not j: continue
                for item in td[-1].select('a[href]'):
                    path=item['href']
                    if not re.search(r'\.pdf(?:$|[?#])',path,re.I):continue
                    if not re.search(r'application[ _-]+form(?:at)?(?:\b|_)|prosecutor application',item.get_text(' ',strip=True),re.I):continue
                    try: form=c.link(url,path)
                    except ValueError:continue
                    if form!=dest and urlparse(form).hostname in {urlparse(url).hostname,'cdn.s3waas.gov.in','cdnbbsr.s3waas.gov.in'}:
                        j['paperForm']=form
                        break
                if urlparse(url).hostname=='nagpur.gov.in' and code=='MH' and 'kotwal' in title.lower():
                    window=re.search(r'online applications? are invited from eligible candidates from (\d{2}/\d{2}/\d{4}) to (\d{2}/\d{2}/\d{4})',desc,re.I)
                    portal=next((a['href'] for a in row.select('a[href]') if re.fullmatch(r'https://kotwalbharti\.in/[a-zA-Z]+',a['href'])),None)
                    if window and portal and dateval(window[1])==dateval(start) and dateval(window[2])==dateval(end):
                        j.update(indexOnly=False,apply=portal)
    elif code=='AS':
        if not rows:raise ValueError('missing APSC table')
        for row in rows:
            td=row.select('td')
            if len(td)!=4 or not td[1].a:continue
            title=c.clean(td[1].a.text)
            dest=add(title,td[1].a['href'],dateval(td[2].text))
            start=re.search(r'START DATE\s*:\s*(\d\d-\d\d-\d{4})',c.clean(row.text),re.I)
            if not start:continue
            j=listing(title,dest,c.clean(td[0].text),dateval(start[1]),dateval(td[3].text),'')
            if not j:continue
            if row.select_one('a[href^="https://apscrecruitment.in"]'):
                j.update(apply='https://apscrecruitment.in/',indexOnly=False)
            try:
                text=c.pdf(dest)
                req=c.extract(text,r'6\.\s*Education Qualification\s*:',r'\(Upload|7\.\s*Age:',620)
                age=re.search(r'not be less than (\d+) years of age and not more than (\d+) years of age as on (\d\d-\d\d-\d{4})',text,re.I)
                if req:j['criteria']=req
                if age:j['extra']=f'Age {age[1]}–{age[2]} on {age[3]} before relaxations.'
                if 'permanent resident of Assam' in text:j['extra']=j.get('extra','')+' Permanent residence in Assam required.'
            except Exception:pass
    elif code=='RJ':
        for a in soup.select('a[href*="RecruitmentAdvertisements/"]')[:100]:
            line=c.clean(a.parent.parent.get_text(' ',strip=True))
            try:day=datetime.strptime(line[:11],'%d %b %Y').date()
            except ValueError:continue
            add(line[12:],a['href'],day)
    elif code=='TR':
        for a in soup.select('a[href*=".pdf"]'):
            if re.search('advt|advertisement|notification|exam|recruitment|answer key',a.text,re.I) and str(today.year) in a['href']:
                add(a.text,a['href'])
    elif code=='UK':
        for row in rows[:100]:
            td=row.select('td')
            if len(td)>6 and row.a and dateval(td[4].text):
                add('UKPSC recruitment notice · '+td[4].text.strip(),row.a['href'],dateval(td[4].text))
    else:
        if not rows:raise ValueError('missing notice table')
        for row in rows[:100]:
            td=row.select('td')
            if code=='CH':
                if row.a and re.search(r'post|recruit|application|vacan',row.a.text,re.I):
                    add(row.a.text,row.a['href'])
                continue
            a=row.select_one('a[href*=".pdf"]')
            if not a: continue
            title=c.clean(a.text)
            if code=='SK':
                title=c.clean(td[0].get_text(' ',strip=True)).split('Issued Date')[0]
                m=re.search(r'Issued Date\s*:\s*(\d{2}/\d{2}/\d{4})',c.clean(row.text))
                if not m:continue
                day=dateval(m[1])
                add(title,a['href'],day)
                syllabus=next((p for p in row.select('a[href]') if 'syllabus' in p.text.lower()),None)
                if syllabus:add('Syllabus · '+title,syllabus['href'],day)
            elif code=='ML':add(title,a['href'],dateval(td[2].text))
            elif code=='AR' and str(today.year) in title:add(title,a['href'])
    return posts,news[:100]

def extend(c,data,last):
    seen={n['url'] for n in data['updates']}
    def run(entry):
        org,reg,url=entry
        source='region-'+reg['code']+'-'+c.uid(url)[:8]
        try:
            jobs,news=crawl.read_index(c,read,reg,org,url)
            return source,jobs,news,c.stamp
        except Exception as exc:
            print('Unavailable',reg['code'],url,type(exc).__name__,flush=True)
            recent=[j for j in last.get('jobs',[]) if j['source']==source and datetime.fromisoformat(j['end'])>c.NOW]
            return source,recent,[n for n in last.get('updates',[]) if n['source']==source],None
    entries=[(i,r,url) for i,r in enumerate(REGIONS,11) for url in r['pages']]
    known={j['id'] for j in data['jobs']}
    crawl.status('regions',0,len(entries))
    with cf.ThreadPoolExecutor(6) as pool:
        tasks=[pool.submit(run,entry) for entry in entries]
        for i,task in enumerate(cf.as_completed(tasks),1):
            source,jobs,news,checked=task.result()
            crawl.status('regions',i,len(entries))
            data['health'][source]=checked
            for j in jobs:
                if j['id'] not in known:
                    data['jobs'].append({**j,'source':source})
                    known.add(j['id'])
            for n in news:
                if n['url'] not in seen:
                    data['updates'].append({**n,'source':source})
                    seen.add(n['url'])
    data['updates'].sort(key=lambda n:n['date'],reverse=True)
