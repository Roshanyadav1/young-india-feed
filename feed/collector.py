"""Collect public board pages. Only explicit application deadlines create jobs."""
import regional, sys, details, crawl, reader
import concurrent.futures as cf
import hashlib
from html import unescape
import io
import json
import logging
import os
from pathlib import Path
import re
import tempfile
import time
from datetime import datetime, timezone, timedelta
from urllib.parse import urljoin, urlparse, unquote
import requests
from bs4 import BeautifulSoup
from pypdf import PdfReader

logging.getLogger("pypdf").setLevel(logging.ERROR)
IST = timezone(timedelta(hours=5, minutes=30))
UP = 'https://www.upsc.gov.in/'
KE = 'https://www.keralapsc.gov.in/'
DL = 'https://dsssb.delhi.gov.in/'
BH = 'https://bpsc.bihar.gov.in/'
IB = 'https://www.ibps.in/'
SSC = 'https://ssc.gov.in/'
RR = 'https://rrb.indianrailways.gov.in/'
ISRO = 'https://www.isro.gov.in/'
DRDO = 'https://www.drdo.gov.in/drdo/en/offerings/vacancies'
RAC = 'https://rac.gov.in/'
IAF = 'https://indianairforce.nic.in/'
AFCAT = 'https://afcat.edcil.co.in/'
# Organisation ids after the regions. The app lists them in the same order.
ISRO_ORG, DRDO_ORG, IAF_ORG = (11+len(regional.REGIONS)+i for i in range(3))
HOSTS = regional.HOSTS | {'www.rcfltd.com','opportunities.rbi.org.in','www.rbi.org.in','rbidocs.rbi.org.in'} | {urlparse(u).hostname for u in (UP, KE, DL, BH, IB, SSC, RR, ISRO, DRDO, RAC, IAF, AFCAT)} | {'upsc.gov.in','keralapsc.gov.in','ibpsreg.ibps.in','upsconline.nic.in','thulasi.psc.kerala.gov.in'}
ROOT = Path(__file__).resolve().parent
CACHE = ROOT / '.cache'
OUT = ROOT / 'public' / 'feed.json'
NOW = datetime.now(IST)
stamp = NOW.isoformat(timespec='seconds')

def link(base, path):
    url = urljoin(base,path.strip()).replace('http://','https://',1).replace(' ','%20')
    p = urlparse(url)
    if p.scheme!='https' or p.netloc not in HOSTS or re.search(r'[\s\\|]',url):
        raise ValueError('unapproved URL')
    return url

def clean(text):
    return ' '.join(text.replace('|',' · ').split())

def uid(text):
    return hashlib.sha256(text.encode()).hexdigest()[:18]

def download(url):
    for _ in range(4):
        with requests.get(link(url,url), timeout=(8,55 if urlparse(url).hostname=="appsc.gov.in" else 24),stream=True,allow_redirects=False,
                          headers={'User-Agent':'YoungIndia/1.0 public recruitment index'}) as r:
            if r.is_redirect:
                url=link(url,r.headers['location'])
                continue
            r.raise_for_status()
            buf=bytearray()
            for chunk in r.iter_content(65536):
                buf.extend(chunk)
                if len(buf)>12000000:
                    raise ValueError('file too large')
            return bytes(buf)
    raise ValueError('redirect limit')

def page(url):
    return BeautifulSoup(download(url).decode('utf-8','replace'),'html.parser')

def pdf(url, pages=4):
    CACHE.mkdir(exist_ok=True)
    dest=CACHE/(uid(url+str(pages))+'.txt')
    if dest.exists() and time.time()-dest.stat().st_mtime<20000:
        return dest.read_text()
    raw=download(url)
    doc=PdfReader(io.BytesIO(raw))
    text=clean(' '.join(p.extract_text() for p in doc.pages[:pages]))
    if text: dest.write_text(text)
    return text

def extract(text, start, stop, limit=480):
    part=re.search(start+r'\s*(.+?)(?='+stop+r'|$)',text,re.I)
    if not part: return ''
    result=part[1].strip(' :-')
    return result if len(result)<=limit else result[:limit].rsplit(' ',1)[0]+'…'

def notice(org,title,url,day=''):
    return dict(id=uid(url+title),org=org,title=clean(title)[:260],url=url,date=day)

def job(org,title,ref,end,url,portal,apply,identifier=None):
    return dict(id=identifier or uid(str(org)+ref),title=clean(title),org=org,ref=ref,
                end=end.isoformat(),pdf=url,portal=portal,apply=apply,level=0,seen=stamp,
                criteria='See the eligibility section in the notice.|पात्रता के लिए विज्ञापन देखें।',
                exam='No separate syllabus matched. Check the official notice.|अलग पाठ्यक्रम नहीं मिला। आधिकारिक सूचना देखें।',topics=[])

def upsc():
    base=UP+'active-examinations/'
    records=[]; news=[]
    rows=page(base).select('tr.exam-table-row')
    if not rows: raise ValueError('no UPSC rows')
    for row in rows:
        name,ref,_,date=[clean(x.text) for x in row.select('td')][:4]
        if date in ('NA','—','-',''): continue
        end=datetime.strptime(date,'%d %b %Y, %I:%M %p').replace(tzinfo=IST)
        if end<=NOW: continue
        dest=link(base,row.a['href'])
        body=download(dest).decode().replace(chr(92)+'"','"')
        match=re.search(r'"notificationUrl":"([^"]+\.pdf)"',body,re.I)
        published=re.search(r'"uploadDate":"(\d+ \w{3} \d{4})"',body)
        day=datetime.strptime(published[1],'%d %b %Y').date().isoformat() if published else ''
        news.append(notice(0,name,dest,day))
        if not match: continue
        url=link(dest,match[1])
        if ref=='—': ref='Departmental exam '+str(end.year)
        j=job(0,name,ref,end,url,dest,'https://upsconline.nic.in/',uid(dest))
        if 'LDCE' in name:
            j['extra']='Departmental competition. Check service restrictions.|विभागीय परीक्षा। सेवा संबंधी शर्तें देखें।'
        records.append(j)
    return records,news

def ads():
    dest=UP+'advertisements/'
    raw=download(dest).decode()
    urls=list(dict.fromkeys(re.findall(r'https://www\.upsc\.gov\.in/uploads/[^ "\\]+Engl[^ "\\]+\.pdf',raw,re.I)))
    if not urls: raise ValueError('no advertisement links')
    records=[];news=[]
    for url in urls[:40]:
        text=pdf(link(dest,url),100)
        title=re.search(r'ADVERTISEMENT NO\.\s*([\d/]+)',text,re.I)
        if not title: continue
        ref=title[1]
        posted=re.search(r'(\d{6,8})\.pdf',url)
        day=datetime.strptime(posted[1],'%d%m%y' if len(posted[1])==6 else '%d%m%Y').date().isoformat() if posted else ''
        news.append(notice(0,'Recruitment advertisement '+ref,url,day))
        match=re.search(r'closing date for submission of online recruitment applications? through website is (\d{4}) hrs on (\d\d-\d\d-\d{4})',text,re.I)
        if not match: continue
        end=datetime.strptime(match[2]+match[1],'%d-%m-%Y%H%M').replace(tzinfo=IST)
        if end<=NOW: continue
        for segment in re.split(r'\d+\.\s*\(Vacancy No\.\s*(\d{11})\)',text)[2::2]:
            name=extract(segment,r'vacanc(?:ies|y) for the post of',r' in | under | RESERVATION',140)
            if not name: continue
            j=job(0,name,ref,end,url,dest,'https://upsconline.nic.in/',uid(url+name))
            age=extract(segment,r' AGE:',r' ESSENTIAL',170)
            req=extract(segment,r'ESSENTIAL QUALIFICATIONS?:',r' DESIRABLE| DUTIES:',700)
            if req: j['criteria']=clean('Age: '+age+' '+req if age else req)
            records.append(j)
    return records,news

def sections(text):
    age=extract(text,r'[67]\s*[.)]?\s*Age(?:\s+limit)?\s*[:–-]?',r'Note|[78]\s*[.)]?\s*Qualif',190)
    req=extract(text,r'[78]\s*[.)]?\s*Qualifications?\s*[:–-]?',r'Note|[89]\s*\.\s*[A-Z]|Mode of|Method of',520)
    return clean((('Age: '+age+' ') if age else '')+req) if req else ''

def enrich(j):
    try:
        text=pdf(j['pdf']) if j['org']==1 else ''
        if j['org']==1:
            ref=re.search(r'CATEGORY\s*(?:NO|NUMBER)\.?\s*:?\s*(\d+)\s*/\s*(\d{4})',text[:200].replace(' ',''),re.I)
            if ref and '/'.join(ref.groups())==j['ref']:
                j['criteria']=sections(text) or j['criteria']
            elif ref and re.fullmatch(r'\d+[&-]\d+/\d{4}',j['ref']):
                start,stop,year=re.split('[&/-]',j['ref'])
                heading=text[:95].replace(' ','').replace('-'+year,'/'+year)
                if start+'/'+year+'-'+stop+'/'+year in heading:
                    req=extract(text,r'[78]\s*[.)]?\s*Qualifications?\s*[:–-]?',r'Note|[89]\s*\.\s*[A-Z]|Mode of|Method of',440)
                    if req:
                        j['criteria']='Check category-specific age, community and service restrictions. Qualification excerpt: '+req
        else:
            if 'CBI (DSP) LDCE' in j['title']:
                j['criteria']='Restricted to eligible CBI department candidates. See the examination rules for service and physical requirements.|केवल पात्र सीबीआई विभागीय उम्मीदवारों के लिए। सेवा और शारीरिक मानकों के लिए परीक्षा नियम देखें।'
            dest=CACHE/(uid(j['pdf'])+'.json')
            if dest.exists() and time.time()-dest.stat().st_mtime<20000:
                parts=json.loads(dest.read_text())
            else:
                document=PdfReader(io.BytesIO(download(j['pdf'])))
                parts={}
                for number,p in enumerate(document.pages[:55],1):
                    content=clean(p.extract_text())
                    if 'syllabus' not in parts and re.search(r'\b(?:syllabus of (?:the )?examination|part [ab] [–-] syllabus|syllabus (?:paper|mathematics|english|for)|scheme and syllabus)\b',content,re.I):
                        parts['syllabus']=j['pdf']+'#page='+str(number)
                    if 'criteria' not in parts:
                        req=extract(content,r'(?:educational qualifications?|conditions? of eligibility|eligibility conditions?)\s*[:–-]',r'Note:|Fee:',480)
                        if len(req)>80: parts['criteria']=req
                dest.write_text(json.dumps(parts))
            j.update(parts)
            if j.get('syllabus'): j['exam']='See syllabus in the examination PDF.|परीक्षा के पीडीएफ में पाठ्यक्रम देखें।'
    except Exception as e:
        print('PDF unavailable',j['ref'],type(e).__name__,flush=True)
    return j

def kerala():
    data=[];news=[]
    rows=[r for r in page(KE+'notifications').select('tr') if r.select_one('td a')]
    if not rows: raise ValueError('no gazettes')
    for row in rows:
        end=datetime.strptime(row.select('td')[-1].text.strip(),'%d-%m-%Y').replace(tzinfo=IST)+timedelta(days=1)
        if end<=NOW: continue
        dest=link(KE,row.a['href'])
        day=datetime.strptime(clean(row.a.text)[-10:],'%d/%m/%Y').date().isoformat()
        news.append(notice(1,row.a.text,dest,day))
        entries=page(dest).select('a[href*=".pdf"]')
        found=0
        for a in entries:
            name=clean(a.text)
            m=re.search(r'\(?Cat\.?\s*No\.?\s*([\d &-]+/\d{4})',name,re.I)
            if not m: continue
            found+=1
            ref=m[1].replace(' ','')
            url=link(dest,a['href'])
            j=job(1,name[:m.start()].strip(' .-'),ref,end,url,dest,'https://thulasi.psc.kerala.gov.in/thulasi/')
            j['day']=day
            if '&' in ref or '-' in ref:
                j['extra']='Multiple categories. Check the exact category in the PDF.|कई श्रेणियाँ हैं। पीडीएफ में सही श्रेणी देखें।'
            data.append(j)
        if not found: raise ValueError('empty gazette')
    try:
        for a in page(KE+'syllabus1').select('a[href*=".pdf"]'):
            ids=re.findall(r'(?<!\d)\d{1,4}/\d{4}',a.text)
            for j in data:
                if j['ref'] in ids:
                    j['syllabus']=link(KE,a['href'])
                    j['exam']='See the official syllabus below.|नीचे आधिकारिक पाठ्यक्रम देखें।'
    except Exception as e: print('Syllabus index unavailable',type(e).__name__)
    return data,news

def delhi():
    items=[]
    for a in page(DL+'dsssb-vacancies').select('li a.tab-view[href*=".pdf"]'):
        date=re.search(r'\d{2}-\d{2}-\d{4}',a.parent.text)
        if date:
            day=datetime.strptime(date[0],'%d-%m-%Y').date().isoformat()
            items.append(notice(7,a.parent.select_one('.tab-title').text,link(DL,a['href']),day))
    if not items: raise ValueError('no Delhi notices')
    return [],items[:100]

def bihar():
    items=[]
    for a in page(BH).select('a[href*=".pdf"]'):
        if re.search(r'(?:notice|verification|result|admit card|advertisement|examination)',a.text,re.I):
            items.append(notice(8,a.text,link(BH,a['href'])))
    if not items: raise ValueError('no BPSC notices')
    return [],items[:8]

def banking():
    items=[]
    for a in page(IB).select('a[href*="ibpsreg.ibps.in"]'):
        name=clean(a.get_text(' ',strip=True))
        m=re.search(r'Registration From (\d\d-\w{3}-\d{4})',name)
        if m and re.match(r'(SBI|RBI|IPPB|RCF|DPA|NABARD|SIDBI)\b',name):
            items.append(notice(4,name[:m.start()],link(IB,a['href']),datetime.strptime(m[1],'%d-%b-%Y').date().isoformat()))
    if not items: raise ValueError('no dated registrations')
    return [],items

def rcf():
    dest='https://www.rcfltd.com/hrrecruitment/recruitment-1'
    jobs=[]; news=[]
    cards=page(dest).select('.card-body')
    if not cards: raise ValueError('no recruitment cards')
    for card in cards:
        a=card.select_one('a[href^="https://ibpsreg.ibps.in/"]')
        if not a or not re.fullmatch(r'https://ibpsreg.ibps.in/\w+/',a['href']): continue
        content=clean(card.get_text(' ',strip=True))
        date=re.search(r'Last date for on-line registration of application by candidates (\d{2}\.\d{2}\.\d{4}) at (\d+:\d{2} [ap]m)',content,re.I)
        if not date: continue
        end=datetime.strptime(' '.join(date.groups()),'%d.%m.%Y %I:%M %p').replace(tzinfo=IST)
        if end<=NOW: continue
        name=content.split('Activity Date')[0].split('by candidates for')[-1].replace('”','').strip(' “')
        start=re.search(r'\d{2}\.\d{2}\.\d{4}',content)
        day=datetime.strptime(start[0],'%d.%m.%Y').date().isoformat() if start else ''
        row=next((row for row in card.select('tr') if re.search('Download (Revised )?Detailed Advertisement',row.text,re.I) and row.a),None)
        if row is None: continue
        url=link(dest,row.a['href'])
        j=job(9,name.title(),'RCF · '+day,end,url,dest,link(dest,a['href']),uid(a['href']))
        j['criteria']='Qualifications vary by post. Read the table in the advertisement.|योग्यता पद के अनुसार बदलती है। विज्ञापन की तालिका देखें।'
        if 'Direct Skill Test' in content:
            j['exam']='Direct skill test. Check the trade-specific requirements in the PDF.|सीधा कौशल परीक्षण। पीडीएफ में ट्रेड की शर्तें देखें।'
        for row in card.select('tr'):
            if row.a and re.search('corrigendum|cancellation',row.text,re.I):
                j['correction']=link(dest,row.a['href'])
                j['extra']=clean(row.get_text(' ',strip=True)).replace('Click Here','')[:210]
                news.append(notice(9,j['extra'],j['correction']))
        try:
            text=pdf(url,35)
        except Exception as e:
            print('RCF PDF unavailable',type(e).__name__)
            text=''
        if 'Advertisement No: 15072026' in text and 'TECHNICIAN (MECHANICAL) TRAINEE' in text and 'Total 56' in text:
            j.update(ref='15072026',title='Technician trainees & equipment attendants|तकनीशियन प्रशिक्षु और उपकरण परिचर',
                     criteria='56 posts. Trainees need an eligible mechanical, electrical or instrumentation diploma and the prescribed training. Equipment attendants have separate licence and experience rules. Compare your route in Table 2 as of 1 February 2026.|56 पद। प्रशिक्षु के लिए संबंधित मैकेनिकल, इलेक्ट्रिकल या इंस्ट्रूमेंटेशन डिप्लोमा और निर्धारित प्रशिक्षण। उपकरण परिचर के लिए लाइसेंस व अनुभव की अलग शर्तें। 1 फरवरी 2026 के अनुसार तालिका 2 देखें।')
            if '80 questions' in text and 'General English' in text:
                j.update(exam='Online test followed by a role-specific skill test.|ऑनलाइन परीक्षा के बाद पद के अनुसार कौशल परीक्षा।',
                         topics=['90 minutes. 80 trade questions and 20 on English, maths, reasoning and general knowledge.|90 मिनट। विषय के 80 प्रश्न और अंग्रेज़ी, गणित, तर्क व सामान्य ज्ञान के 20 प्रश्न।'])
        if 'Advertisement No: 05122026' in text and 'NURSE GRADE II' in text and 'Total 07' in text:
            j.update(ref='05122026',title='Nurse, X-ray technician, crane & boiler roles|नर्स, एक्स-रे तकनीशियन, क्रेन और बॉयलर पद',
                     criteria='7 positions. Crane attendants need SSC, heavy vehicle and mobile crane licences. Nursing, X-ray and boiler posts each require different training. Check experience, registration and age in Table 2 as of 1 December 2026.|7 पद। क्रेन परिचर के लिए SSC, भारी वाहन और मोबाइल क्रेन लाइसेंस। अन्य पदों के लिए अलग प्रशिक्षण। 1 दिसंबर 2026 को अनुभव, पंजीकरण और आयु तालिका 2 में जाँचें।')
            if 'The Skill test will consist' in text:
                j['topics']=['Boiler operation tests practical skills and safety. Crane roles include driving. Nurse and X-ray roles cover equipment, patient preparation, safety and computer awareness.|बॉयलर के लिए व्यावहारिक कौशल और सुरक्षा, क्रेन के लिए ड्राइविंग। नर्स और एक्स-रे के लिए उपकरण, रोगी की तैयारी, सुरक्षा और कंप्यूटर ज्ञान।']
        jobs.append(j)
        news.append(notice(9,j['title'].split('|')[0],url,day))
    return jobs,news

def rbi():
    """Read the live vacancy index. A job needs a dated registration on IBPS."""
    root='https://opportunities.rbi.org.in/Scripts/Vacancies.aspx'
    listing=page(root)
    day=None;news=[];posts=[];known=set();checked=False
    for row in listing.select('tr'):
        label=clean(row.get_text(' ',strip=True))
        try:
            day=datetime.strptime(label,'%b %d, %Y').date()
            checked=True
            continue
        except ValueError:pass
        if not day or not 0<=(NOW.date()-day).days<=90:continue
        a=row.select_one('td.link2 > a[href]')
        if not a or not re.fullmatch(r'bs_viewcontent\.aspx\?Id=\d+',a['href'],re.I):continue
        url=link(root,a['href'])
        if url in known:continue
        known.add(url)
        title=clean(a.get_text(' ',strip=True))
        news.append(notice(10,title,url,day.isoformat()))
        if not re.match(r'Recruitment (?:for|of)',title,re.I):continue
        board=page(url)
        forms={x['href'] for x in board.select('a[href]') if
               re.fullmatch(r'https://ibpsreg\.ibps\.in/[a-zA-Z0-9_]+/',x['href'])}
        if len(forms)!=1:continue
        apply=link(url,forms.pop())
        body=clean(page(apply).get_text(' ',strip=True))
        end=re.search(r'Closure of registration of application (\d{2}/\d{2}/\d{4})\s*\(?(\d{2}:\d{2} [AP]M)',body,re.I)
        if not end:continue
        when=datetime.strptime(' '.join(end.groups()),'%d/%m/%Y %I:%M %p').replace(tzinfo=IST)
        if when<=NOW:continue
        ref='RBI '+url.split('=')[-1]
        if url.endswith('Id=5241') and apply.endswith('/rbiocsgaug26/'):
            ref='PY 2026'
            title='Grade A Officer (General) · CSG'
        j=job(10,title,ref,when,url,url,apply)
        content=clean(board.get_text(' ',strip=True))
        j['exam']=extract(content,r'10 Scheme of Selection',r'Important Instructions',380) or j['exam']
        j['criteria']=extract(content,r'Minimum Educational Qualifications',r'Note|6\s+Age',560) or j['criteria']
        posts.append(j)
    if not checked:raise ValueError('RBI vacancy layout changed')
    return posts,news

def ssc_api(path,**params):
    url=requests.Request('GET',SSC+'api/'+path,params=params).prepare().url
    body=json.loads(download(url))
    if str(body.get('statusCode'))!='200' or not isinstance(body.get('data'),list):
        raise ValueError('SSC portal response changed')
    return body['data']

def ssc_file(row):
    for item in row.get('attachments') or []:
        path=(item.get('path') or '').replace(chr(92),'/')
        if path.lower().endswith('.pdf'):
            return link(SSC,'api/attachment/'+path)

def ssc_time(value,last=False):
    if len(value)==10:
        day=datetime.strptime(value,'%Y-%m-%d').replace(tzinfo=IST)
        return day+timedelta(hours=23,minutes=59) if last else day
    return datetime.fromisoformat(value.replace('Z','+00:00')).astimezone(IST)

def ssc():
    """Open applications and the notice board from the public SSC portal."""
    board=ssc_api('general-website/portal/notice-boards',page=1,limit=40,contentType='notice-boards',
                  key='createdAt',order='DESC',isAttachment='true',language='english',
                  attributes='id,headline,examId,contentType,redirectUrl,startDate,endDate,language,createdAt')
    news=[];files={}
    for row in board:
        url=ssc_file(row)
        if not url: continue
        day=ssc_time(row['createdAt']).date().isoformat()
        news.append(notice(2,unescape(row['headline']),url,day))
        if re.match(r'notice of\b',clean(row['headline']),re.I):
            files.setdefault(row.get('examId'),url)
    jobs=[]
    for row in ssc_api('admin/5.1/liveExams'):
        if not row.get('applicationEndDate') or row.get('isActive') is False: continue
        end=ssc_time(row['applicationEndDate'],True)
        if end<=NOW: continue
        name=clean(unescape(row['examName']))
        url=ssc_file(row) or files.get(row.get('examId'))
        ref=row['examCode']+' '+str(row['examYear'])
        j=job(2,name,ref,end,url or SSC,SSC,SSC,uid('ssc'+row['id']))
        start=row.get('applicationStartDate')
        if start and ssc_time(start)<end: j['starts']=ssc_time(start).isoformat()
        j['criteria']='Eligibility differs by exam. Read the notice on the official SSC portal.|पात्रता हर परीक्षा में अलग है। आधिकारिक SSC पोर्टल पर विज्ञापन देखें।'
        notes=[]
        if 'departmental' in name.lower():
            notes.append('Departmental exam for serving government staff only.|केवल कार्यरत सरकारी कर्मचारियों के लिए विभागीय परीक्षा।')
        if not url:
            notes.append('No direct notice file yet. Find it on the official SSC portal.|विज्ञापन का सीधा लिंक अभी नहीं है। आधिकारिक SSC पोर्टल पर देखें।')
        if notes: j['extra']=' '.join(x.split('|')[0] for x in notes)+'|'+' '.join(x.split('|')[1] for x in notes)
        jobs.append(j)
    return jobs,news

# First match wins, so the narrower names come first.
RAIL_POSTS = [(r'under[\s-]*graduate','NTPC (Under Graduate)'),(r'NTPC','NTPC (Graduate)'),
    (r'loco\s*pilot|\bALP\b','Assistant Loco Pilot'),(r'section\s*controller','Section Controller'),
    (r'station\s*master','Station Master'),(r'junior\s*engineer|\bJE\b','Junior Engineer'),
    (r'para[\s-]*medical','Paramedical'),(r'ministerial|isolated','Ministerial and Isolated categories'),
    (r'level[\s-]*1\b','Level 1'),(r'technician','Technician')]

def rail_post(text):
    return next((name for pattern,name in RAIL_POSTS if re.search(pattern,text,re.I)),'')

def rail_rows(html):
    rows=[]
    for tr in BeautifulSoup(html,'html.parser').select('tr.publicR'):
        cells=tr.find_all('td')
        if len(cells)<5: continue
        day=datetime.strptime(clean(cells[4].get_text()),'%d-%m-%Y').date()
        files=[(o.get_text(strip=True),o['value']) for o in tr.select('option[value^="/"]')]
        files.sort(key=lambda f:f[0]!='English')
        rows.append((clean(cells[3].get_text()),day,link(RR,files[0][1]) if files else ''))
    return rows

def closing_date(text):
    found=re.search(r'closing date[^0-9]{0,90}?(\d{2})[./-](\d{2})[./-](20\d{2})(?:\s*\(?\s*(\d{1,2}):(\d{2}))?',text,re.I)
    if not found: return None
    day,month,year,hour,minute=found.groups()
    return datetime(int(year),int(month),int(day),int(hour or 23),int(minute or 59),tzinfo=IST)

def rrb():
    """Centralised Employment Notices shared by all Railway Recruitment Boards.

    The portal refuses a file link opened without first visiting it, so listings
    link to the portal and say where the notice is.
    """
    home=RR+'bengaluru'
    with requests.Session() as session:
        session.headers['User-Agent']='YoungIndia/1.0 public recruitment index'
        def read(url,**params):
            body=bytearray()
            with session.get(link(url,url),params=params,headers={'Referer':home},timeout=(8,30),
                             allow_redirects=False,stream=True) as r:
                r.raise_for_status()
                for chunk in r.iter_content(65536):
                    body.extend(chunk)
                    if len(body)>12000000: raise ValueError('file too large')
            if b'Request Rejected' in body[:600]: raise ValueError('Railway portal refused the request')
            return bytes(body)
        def text_of(url,**params):
            return read(url,**params).decode('utf-8','replace')
        cens=set(re.findall(r'getdata\?cennum=(\d\d/20\d\d)&',text_of(home)))
        cens=[c for c in cens if int(c[-4:])>=NOW.year-1]
        if not cens: raise ValueError('no Railway notices')
        jobs=[];news=[];read_any=False
        for cen in sorted(cens,key=lambda c:(c[-4:],c[:2]),reverse=True):
            rows=rail_rows(text_of(RR+'getdata',cennum=cen,loc='bengaluru',category='Notification'))
            if not rows: continue
            read_any=True
            for title,day,_ in rows:
                if 0<=(NOW.date()-day).days<=90:
                    headline='CEN '+cen+': '+title
                    news.append(notice(3,headline,home+'#'+uid(headline)[:8],day.isoformat()))
            full=[r for r in rows if r[2] and re.search(r'detailed.*(?:notification|notice|CEN)|official notification',r[0],re.I)
                  and not re.search(r'corrigendum|frequently|\(?hindi',r[0],re.I)]
            # Applications close within weeks of publication; older files are not read.
            if not full or (NOW.date()-full[-1][1]).days>150: continue
            _,day,url=full[-1]
            pages=PdfReader(io.BytesIO(read(url))).pages[:6]
            text=clean(' '.join(p.extract_text() for p in pages))
            end=closing_date(text)
            if not end: raise ValueError('no closing date in CEN '+cen)
            if end<=NOW: continue
            post=rail_post(' '.join(r[0] for r in rows)+' '+url) or rail_post(text[:1500])
            j=job(3,'Railway '+(post or 'recruitment')+' · CEN '+cen,'CEN '+cen,end,home,home,
                  'https://www.rrbapply.gov.in/',uid('rrb'+cen))
            j['day']=day.isoformat()
            j['extra']=f'On the official portal, open Recruitment (CENs), then {cen}, then Notification.|आधिकारिक पोर्टल पर Recruitment (CENs), फिर {cen}, फिर Notification खोलें।'
            jobs.append(j)
        if not read_any: raise ValueError('Railway notice layout changed')
    return jobs,news

MONTHS = 'jan feb mar apr may jun jul aug sep oct nov dec'.split()

def read_date(text):
    """A date such as 'May 19, 2026', '19 th June 2026', '18 DEC 26' or '19.06.2026'."""
    t=re.sub(r'(\d)\s*(?:st|nd|rd|th)\b',r'\1',text,flags=re.I).strip()
    m=re.fullmatch(r'(\d{1,2})[./-](\d{1,2})[./-](\d{4})',t)
    if m: day,month,year=map(int,m.groups())
    else:
        m=re.fullmatch(r'(\d{1,2})\s*([A-Za-z]{3,})\.?,?\s*(\d{4}|\d{2})',t)
        if m: day,name,year=m.groups()
        else:
            m=re.fullmatch(r'([A-Za-z]{3,})\.?\s*(\d{1,2}),?\s*(\d{4})',t)
            if not m: return None
            name,day,year=m.groups()
        if name[:3].lower() not in MONTHS: return None
        day,month,year=int(day),MONTHS.index(name[:3].lower())+1,int(year)
    if year<100: year+=2000
    return datetime(year,month,day,23,59,tzinfo=IST)

WRITTEN_DATE = r'(\d{1,2}(?:\s*(?:st|nd|rd|th))?[\s./-]*(?:[A-Za-z]{3,}|\d{1,2})[\s./,-]*(?:20)?\d{2})'

def isro():
    """Opening and closing dates from the ISRO current opportunities page."""
    listing=ISRO+'CurrentOpportunities.html'
    jobs=[];news=[];found=0
    for row in page(listing).select('div.row'):
        cells=[clean(x.get_text(' ')) for x in row.find_all('div',recursive=False)]
        a=row.select_one('a[href$=".html"]')
        if len(cells)!=6 or not a: continue
        start,end=read_date(cells[3]),read_date(cells[4])
        if not end: continue
        found+=1
        url=link(listing,a['href'])
        if start and 0<=(NOW.date()-start.date()).days<=90:
            news.append(notice(ISRO_ORG,cells[1],url,start.date().isoformat()))
        if end<=NOW: continue
        j=job(ISRO_ORG,cells[1],cells[2],end,url,listing,url,uid('isro'+cells[2]))
        if start and start<end: j['starts']=start.replace(hour=0,minute=0).isoformat()
        jobs.append(j)
    if not found: raise ValueError('ISRO listing layout changed')
    return jobs,news

def drdo():
    """Laboratory notices: apprentices, research fellows and technical posts.

    The site gives the dates a notice is displayed, which are not always the
    application deadline, so these are marked as notices.
    """
    jobs=[];news=[];seen=set()
    for number in range(5):
        url=DRDO+('?page='+str(number) if number else '')
        current=0
        for a in page(url).select('a[href*="/offerings/vacancies/"]'):
            card=a
            while card is not None and 'End Date' not in card.get_text(): card=card.parent
            if card is None: continue
            parts=list(card.stripped_strings)
            if parts.count('End Date')!=1: continue
            dest=link(DRDO,a['href'])
            if dest in seen: continue
            seen.add(dest)
            start=read_date(parts[parts.index('Start Date')+1])
            last=read_date(parts[parts.index('End Date')+1])
            # A notice left on display for months is past its application window.
            if not start or not last or last<=NOW or (NOW-start).days>180: continue
            current+=1
            title=parts[0]
            # Result lists and openings only for retired officials or students on internship.
            if re.search(r'\b(?:list of|selected|shortlisted|result|retired|internship)',title,re.I): continue
            news.append(notice(DRDO_ORG,title,dest,start.date().isoformat()))
            ref=parts[parts.index('Advertisement No')+1]
            if ref=='Published Date': ref='Published '+start.strftime('%d-%m-%Y')
            j=job(DRDO_ORG,title[:245],ref,
                  last.replace(hour=0,minute=0)+timedelta(days=1),dest,DRDO,'',uid(dest))
            j.update(day=start.date().isoformat(),dateOnly=True,indexOnly=True)
            jobs.append(j)
        if not current: break
    if not seen: raise ValueError('DRDO listing layout changed')
    return jobs,news

def rac():
    """Scientist recruitment advertisements from the DRDO assessment centre."""
    files={}
    for a in page(RAC).select('a[href*=".pdf"]'):
        m=re.search(r'advt_(\d+)(?:_v\d+)?(_brief)?\.pdf',a['href'])
        if m: files.setdefault(int(m[1]),link(RAC,a['href']))
    if not files: raise ValueError('no RAC advertisements')
    jobs=[]
    for number in sorted(files,reverse=True)[:4]:
        text=pdf(files[number],8)
        dates=[read_date(x) for x in re.findall(r'(?:closing|last) date[^0-9]{0,90}?'+WRITTEN_DATE,text,re.I)]
        dates=[d for d in dates if d]
        if not dates or max(dates)<=NOW: continue
        ref='Advertisement '+str(number)
        j=job(DRDO_ORG,'DRDO scientists · '+ref,ref,max(dates),files[number],RAC,RAC,uid('rac'+str(number)))
        jobs.append(j)
    return jobs,[]

def iaf():
    """AFCAT officer entry. Other Air Force entries have no readable source yet."""
    home=page(AFCAT)
    banner=clean(home.get_text(' '))
    notices={}
    for a in home.select('a[href*=".pdf"]'):
        m=re.search(r'Notification for AFCAT (\d+) of (\d{4})',unquote(a['href']),re.I)
        if m: notices[(m[2],m[1])]=link(AFCAT,a['href'])
    if not notices: raise ValueError('no AFCAT notification')
    year,number=max(notices)
    name='AFCAT '+number.zfill(2)+'/'+year
    text=pdf(notices[(year,number)],3)
    window=re.search(r'submission\s*of\s*Online\s*Applications?\W*'+WRITTEN_DATE+r'.{0,20}?\bto\s*'+WRITTEN_DATE,text,re.I)
    start,end=(read_date(window[1]),read_date(window[2])) if window else (None,None)
    if not start or not end: raise ValueError('no AFCAT application window')
    extended=re.search(re.escape(name)+r'\s+HAS BEEN EXTENDED FROM .{5,20}? TO '+WRITTEN_DATE,banner,re.I)
    if extended: end=max(end,read_date(extended[1]) or end)
    news=[]
    if 0<=(NOW.date()-start.date()).days<=90:
        news.append(notice(IAF_ORG,name+' notification',IAF+'#'+uid(name)[:8],start.date().isoformat()))
    if end<=NOW: return [],news
    j=job(IAF_ORG,'Air Force officer entry · '+name,name,end,IAF,IAF,IAF,uid(name))
    j['starts']=start.replace(hour=0,minute=0).isoformat()
    j['extra']='Apply at afcat.edcil.co.in, the website named in the notification.|afcat.edcil.co.in पर आवेदन करें, जो अधिसूचना में दी गई वेबसाइट है।'
    return [j],news

# These sites do not answer GitHub's servers. A check from another machine
# (scripts/refresh.sh) stays valid for two days.
HOME_ONLY = {'ssc','rrb','drdo','rac','iaf'}

def recent(value):
    return bool(value) and NOW-datetime.fromisoformat(value)<timedelta(hours=48)

boards=[upsc,ads,kerala,delhi,bihar,banking,rcf,rbi,ssc,rrb,isro,drdo,rac,iaf]

def collect(last):
    jobs={};news={};health={}
    for i,fn in enumerate(boards):
        crawl.status('boards',i,len(boards))
        source=fn.__name__
        try:
            posts,items=fn()
            health[source]=stamp
        except Exception as e:
            print(source,type(e).__name__,str(e)[:100],flush=True)
            posts=[j for j in last.get('jobs',[]) if j['source']==source and datetime.fromisoformat(j['end'])>NOW]
            items=[n for n in last.get('updates',[]) if n['source']==source]
            checked=last.get('health',{}).get(source)
            health[source]=checked if source in HOME_ONLY and recent(checked) else None
        for j in posts:
            jobs[j['id']]={**j,'source':source}
        for n in items:
            if n['url'] not in [x['url'] for x in news.values()]:
                news[n['id']]={**n,'source':source}
        print(source,len(posts),len(items),flush=True)
    if not any(health.values()) and not os.environ.get('YI_RUN'):
        raise RuntimeError('no job boards accessible, retaining previous feed')
    return dict(version=1,generated=stamp,checkedAt=stamp,health=health,jobs=list(jobs.values()),
                updates=sorted(news.values(),key=lambda n:n['date'],reverse=True))

def publish(data):
    OUT.parent.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w',dir=OUT.parent,delete=False) as f:
        json.dump(data,f,ensure_ascii=False,separators=(',',':'))
    os.chmod(f.name,0o644)
    os.replace(f.name,OUT)

def main():
    last=json.loads(OUT.read_text()) if OUT.exists() else {}
    data=collect(last)
    crawl.status('guides')
    with cf.ThreadPoolExecutor(2) as pool:
        list(pool.map(enrich,[j for j in data['jobs'] if j['source'] in ('kerala','upsc') and j['seen']==stamp]))
    data['updates']=[n for n in data['updates'] if n['org']!=4 or not any(n['url']==j['apply'] for j in data['jobs'])]
    regional.extend(sys.modules[__name__],data,last)
    details.enrich(sys.modules[__name__],data)
    if not any(data['health'].values()):raise RuntimeError('No sites responded')
    crawl.trim(sys.modules[__name__],data)
    # Make current listings available while scans run. Preserve previously
    # extracted clues for the same PDF until we have a fresh reading.
    prior={j['pdf']:j['readings'] for j in last.get('jobs',[]) if j.get('readings')}
    early={**data,'jobs':[dict(j,readings=prior[j['pdf']]) if j['pdf'] in prior else j for j in data['jobs']]}
    publish(early)
    reader.process(sys.modules[__name__],data)
    data['generated']=datetime.now(IST).isoformat(timespec='seconds')
    crawl.trim(sys.modules[__name__],data)
    publish(data)
    crawl.status('done',len(data['jobs']),len(data['updates']),data['documents']['incomplete'])
    print('Published',len(data['jobs']),'jobs and',len(data['updates']),'updates')

if __name__=='__main__':
    with crawl.session():main()
