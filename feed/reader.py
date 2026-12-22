"""Local OCR with page evidence. Never infer a live deadline from scan text."""
import hashlib, io, json, os, re, shutil, subprocess, tempfile, time, unicodedata
from pathlib import Path
from datetime import datetime
from urllib.parse import urlparse
from concurrent.futures import ThreadPoolExecutor,as_completed
import crawl

LANG=dict(MH='mar',TN='tam',GJ='guj',WB='ben',AP='tel',TS='tel',KA='kan',KL='mal',OD='ori',PB='pan',JK='urd',AS='asm',BR='hin',JH='hin',CG='hin',MP='hin',UP='hin',DL='hin',UK='hin',HR='hin',RJ='hin',HP='hin',DN='guj')
FIELDS={
 'eligibility':r'educational qualifications?|essential qualifications?|eligibility criteria|minimum qualifications?|qualification required|age limit|शैक्षिक योग्यता|शैक्षणिक (?:अर्हता|पात्रता|योग्यता)|वयोमर्यादा|आयु सीमा|शैक्षणिक पात्रता|शैक्षणिक अर्हता|न्यूनतम योग्यता|किमान शैक्षणिक|शैक्षणिक योग्यता|கல்வித் தகுதி|கல்வித்தகுதி|வயது வரம்பு|യോഗ്യത|വിദ്യാഭ്യാസ യോഗ്യത|ವಿದ್ಯಾರ್ಹತೆ|ಶೈಕ್ಷಣಿಕ ಅರ್ಹತೆ|ଯୋଗ୍ୟତା|ਯੋਗਤਾ|શૈક્ષણિક લાયકાત|শিক্ষাগত যোগ্যতা|విద్యార్హత',
 'syllabus':r'പാഠ്യപദ്ധതി|ಪಠ್ಯಕ್ರಮ|ପାଠ୍ୟକ୍ରମ|ਸਿਲੇਬਸ|\bsyllabus\b|topics (?:covered|for the exam)|पाठ्यक्रम|अभ्यासक्रम|सामान्य ज्ञान|பாடத்திட்டம்|અભ્યાસક્રમ|পাঠ্যসূচি|సిలబస్',
 'deadline':r'അവസാന തീയതി|ಕೊನೆಯ ದಿನಾಂಕ|ଶେଷ ତାରିଖ|ਆਖਰੀ ਮਿਤੀ|last date (?:and time )?(?:of|for|to)|closing date|submit.{0,40}(?:by|before)|अंतिम (?:तिथि|दिनांक|मुदत|तारीख)|अर्ज (?:सादर|स्वीकार).{0,30}दिनांक|अंतिम तारीख|आवेदन.{0,22}अंतिम तिथि|अन्तिम तिथि|கடைசி நாள்|இறுதி நாள்|છેલ્લી તારીખ|শেষ তারিখ|చివరి తేదీ',
 'application':r'അപേക്ഷാ ഫോറം|ಅರ್ಜಿ ಸಲ್ಲಿಸಲು|ଆବେଦନ ପତ୍ର|ਅਰਜ਼ੀ ਫਾਰਮ|apply online|online application|how to apply|application (?:form|portal)|ऑनलाइन आवेदन|अर्ज करण्याची|अर्जदाराने|अर्जदारांनी|विहित नमुन्यातील अर्ज|ऑनलाईन पद्धतीने|ऑनलाईन अर्ज|விண்ணப்பம்|અરજી|আবেদন|దరఖాస్తు'
}
URL=re.compile(r"https://[a-z0-9.-]+/[^\s<>|]*",re.I)
DATE=re.compile(r'(?<!\d)(\d{1,2})[. /-](\d{1,2})[. /-](20\d\d)(?!\d)')
def binary(name):
    p=Path('/opt/homebrew/bin')/name
    return str(p) if p.is_file() else shutil.which(name)

def recognize(path,number,lang,models):
    # Bound output resolution and runtime per page.
    env=dict(os.environ,OMP_THREAD_LIMIT='1')
    image=subprocess.run([binary('pdftoppm'),'-f',str(number),'-l',str(number),'-singlefile',
          '-scale-to','1570','-gray',str(path)],capture_output=True,timeout=18,check=True).stdout
    args=[binary('tesseract'),'stdin','stdout','--tessdata-dir',str(models),'-l',lang,
          '--psm','3','-c','tessedit_create_tsv=1']
    tsv=subprocess.run(args,input=image,capture_output=True,env=env,timeout=35,check=True).stdout.decode('utf8','replace')
    lines={};scores=[]
    for row in tsv.splitlines()[1:]:
        f=row.split('\t',11)
        if len(f)!=12 or f[0]!='5' or not f[-1].strip():continue
        scores.append(float(f[10]))
        lines.setdefault(tuple(f[2:5]),[]).append(f[-1])
    if not scores or sum(scores)/len(scores)<48:return ''
    return '\n'.join(' '.join(a) for a in lines.values())

def extract(text,page,origin,today):
    text=unicodedata.normalize('NFKC',text)
    text=''.join(str(unicodedata.decimal(x)) if x.isdecimal() else x for x in text)
    text='\n'.join(' '.join(line.replace('|',' ').split()) for line in text.splitlines())
    found=[]
    for kind,pattern in FIELDS.items():
        m=next((m for m in re.finditer(pattern,text,re.I)
                if not (kind=='eligibility' and re.search(r'my candidature|place of vacancies|बोर्ड//|शैक्षणिक पात्रता पूर्ण करीत|प्राप्तांक|अंकसूची|संस्था का नाम|बोर्ड /|/जातीचे|उत्तीर्ण उत्तीर्ण|પ્રમાણપત્રોની|प्रमाण पत्र/|photocop|self.attested',text[m.start():m.start()+115],re.I))
                and not (kind=='syllabus' and re.search(r'पदवी/पदविका|syllabus and\s+scheme of the examination|का प्रमाण पत्र|not (?:yet )?available|will be (?:published|uploaded|notified)|refer to the website',text[m.start():m.start()+80],re.I))),None)
        if not m:continue
        snippet=text[m.start():m.start()+260]
        if kind=='deadline':
            values=set()
            line=snippet.splitlines()[0]
            if not DATE.search(line) and len(snippet.splitlines())>1 and not re.search(r'\d',line):
                line+=' '+snippet.splitlines()[1]
            for day,month,year in DATE.findall(line[:120]):
                try:date=datetime(int(year),int(month),int(day)).date()
                except ValueError:continue
                if -90<=(date-today).days<=366:values.add(date)
            if len(values)!=1 or re.search('extension|extended|cancel|revised|संशोधित|रद्द',line,re.I):continue
            snippet=next(iter(values)).strftime('%d %b %Y')
        elif kind=='application':
            url=URL.search(snippet)
            if not url or not urlparse(url[0]).hostname:continue
            # Unverified OCR URLs must never become tappable or be fetched.
            snippet=urlparse(url[0]).hostname or ''
        else:
            snippet=' '.join(URL.sub('',snippet).split())
            if re.search(r'www[.]|https?:|[a-z0-9-]+[.](?:in|com|org)\b',snippet,re.I):continue
            if len(snippet)<30:continue
            if len(snippet)>=250:snippet=snippet.rsplit(' ',1)[0]+'…'
        found.append(dict(kind=kind,page=page,text=snippet,origin=origin))
    return found

def write(path,content):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        f.write(content)
    os.replace(f.name,path)

def inspect_pdf(c,j):
    folder=c.CACHE/'docs';models=c.CACHE/'models'
    path=folder/(c.uid(j['pdf'])+'.pdf')
    if not path.exists() or time.time()-path.stat().st_mtime>20000:
        raw=c.download(j['pdf'])
        if not raw.startswith(b'%PDF'):raise ValueError('not a PDF')
        write(path,raw)
    raw=path.read_bytes()
    lang=LANG.get(j.get('region',{1:'KL',7:'DL',8:'BR'}.get(j['org'])),'eng')
    lang=lang+'+eng' if lang!='eng' and (models/(lang+'.traineddata')).exists() else 'eng'
    digest=hashlib.sha256(raw).hexdigest()
    doc=c.PdfReader(io.BytesIO(raw))
    hits={};scans=0;failures=0
    # Include annexures at the end, where application instructions are common.
    n=len(doc.pages)
    for index in sorted(set(range(min(n,10)))|set(range(max(0,n-3),n))):
        if index>=5000:continue
        page=doc.pages[index]
        try:text=page.extract_text() or ''
        except Exception:text=''
        origin='text'
        if sum(x.isalpha() for x in text)<70 or len(re.findall('[\x00-\x08\ufffd]',text))>8:
            origin='ocr';scans+=1
            cache=folder/f'{digest}-{index}-{lang}-v1.txt'
            try:
                if cache.exists():text=cache.read_text()
                else:
                    text=recognize(path,index+1,lang,models)
                    if text:write(cache,text.encode())
                if not text:failures+=1
            except (OSError,subprocess.SubprocessError,TypeError):
                failures+=1
                continue
        for hit in extract(text,index+1,origin,c.NOW.date()):
            field=hit['kind']
            if field=='deadline':
                if not j.get('indexOnly'):continue
                if j.get('day') and datetime.strptime(hit['text'],'%d %b %Y').date().isoformat()<j['day']:continue
            if field=='eligibility' and not j['criteria'].startswith(('Check the original','See the eligibility')):continue
            if field=='application' and (j.get('apply') or j.get('paperForm')):continue
            if field=='syllabus' and j.get('syllabus'):continue
            if field=='application':
                # Require an exact PDF hyperlink on the same page, an explicit
                # application label and the issuer's own trusted HTTPS host.
                for ann in (page['/Annots'] if '/Annots' in page else []) or []:
                    action=ann.get_object().get('/A')
                    if not action:continue
                    target=action.get_object().get('/URI','')
                    if not isinstance(target,str) or not target.startswith('https://'):continue
                    if urlparse(target).hostname!=urlparse(j['portal']).hostname:continue
                    if not re.search(r'(apply online|application portal)\s*[:–-]?\s*'+re.escape(target)+r'(?=\s|$)',text,re.I):continue
                    if c.link(j['portal'],target)==target:j['noticeLink']=target
            if field=='deadline' and field in hits and (not hits[field] or hits[field]['text']!=hit['text']):
                hits[field]=None
            else:hits.setdefault(field,hit)
    if any(hits.values()):j['readings']=[v for v in hits.values() if v]
    return scans,failures

def process(c,data):
    (c.CACHE/'docs').mkdir(exist_ok=True,parents=True)
    jobs=[j for j in data['jobs'] if data['health'].get(j['source']) and
          '.pdf' in j['pdf'].lower() and (j.get('indexOnly') or not j.get('syllabus') and not j.get('scheme'))]
    pages=errors=found=0
    crawl.status('documents',0,len(jobs))
    with ThreadPoolExecutor(3) as pool:
        futures={pool.submit(inspect_pdf,c,j):j for j in jobs}
        for i,f in enumerate(as_completed(futures),1):
            try:
                scanned,failed=f.result()
                pages+=scanned;errors+=int(bool(failed))
                found+=int(bool(futures[f].get('readings')))
            except Exception as exc:
                print('Document unavailable',futures[f]['ref'],type(exc).__name__,flush=True)
                errors+=1
            crawl.status('documents',i,len(jobs),errors)
    data['documents']=dict(total=len(jobs),scans=pages,incomplete=errors,withEvidence=found)
    print(data['documents'],flush=True)
    for p in (c.CACHE/'docs').iterdir():
        if p.suffix in ('.txt','.pdf') and time.time()-p.stat().st_mtime>7*86400:p.unlink(missing_ok=True)
