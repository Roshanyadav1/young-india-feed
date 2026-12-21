"""Only use document-specific instructions for matching notices."""
import re

def complete(j):
    url = j['pdf']
    if j.get('region')=='MH' and j.get('ref')=='Nagpur':nagpur(j)
    if j.get('indexOnly'):
        # A display window and a district index are not application details.
        j['apply'] = ''
    if j['org'] == 9 and j['topics'] and j['ref'] in {'15072026','05122026'}:
        j['scheme'] = url + '#page=13'
    if j.get('region') == 'AS' and j['ref'] == '14/2026' and url.endswith('/Advt_14_2026_APGCL.pdf'):
        j.update(scheme=url+'#page=2',
                 exam='Two papers. See section 7 for marks and timings.|दो पेपर। अंक और समय के लिए खंड 7 देखें।',
                 topics=['English précis, essays, grammar and composition. General knowledge.|अंग्रेज़ी में संक्षेपण, निबंध, व्याकरण और रचना। सामान्य ज्ञान।',
                         'Class 10 maths and one degree-level option from Accountancy, Statistics or Maths.|कक्षा 10 का गणित और स्नातक स्तर पर लेखाशास्त्र, सांख्यिकी या गणित में से एक।'])
    if j.get('region') == 'LA' and url.endswith('/2026/12/17976642488653.pdf') and 'LSSSSB/2026/01' in j['title']:
        j.update(ref='LSSSSB/2026/01',title='Ladakh graduate and higher-level posts|लद्दाख स्नातक और उच्च स्तर के पद',
                 starts='2026-12-22T10:00:00+05:30',end='2027-01-22T18:00:00+05:30',
                 indexOnly=False,dateOnly=False,apply='https://lssssb.ladakh.gov.in/',
                 criteria='Ladakh domicile certificate required. Age 18–40 on 1 January 2026 before relaxations. Check degree, subject and experience by post code in Appendix X.|लद्दाख का अधिवास प्रमाणपत्र आवश्यक। 1 जनवरी 2026 को आयु 18–40 वर्ष, छूट से पहले। परिशिष्ट X में पद के अनुसार डिग्री, विषय और अनुभव देखें।',
                 syllabus=url+'#page=42',exam='Tablet-based test. Paper I starts on page 42. Match your post code to the papers in section 13 and Appendices B–V.|टैबलेट आधारित परीक्षा। पेपर I पृष्ठ 42 पर है। खंड 13 और परिशिष्ट B–V में पद कोड के अनुसार पेपर देखें।')
    if j.get('region') == 'DN' and url.endswith('/2026/12/20261208338484894.pdf'):
        j.update(title='Primary and upper primary teachers · Samagra Shiksha|प्राथमिक और उच्च प्राथमिक शिक्षक · समग्र शिक्षा',
                 criteria='Check the teaching qualification and medium for your post. Upper primary maths/science requires a BSc and language posts require a BA in the respective language. See pages 1–2 for all routes.|शिक्षण योग्यता और माध्यम जाँचें। उच्च प्राथमिक गणित व विज्ञान के लिए बीएससी और भाषा के लिए संबंधित भाषा में बीए आवश्यक है। सभी विकल्प पृष्ठ 1–2 पर देखें।',
                 paperForm=url+'#page=4',extra='Submit separate hard copies for each post to the office listed on page 3.|हर पद के लिए अलग कागज़ी आवेदन पृष्ठ 3 पर दिए कार्यालय में जमा करें।')
    if j['org']==10 and j['ref']=='PY 2026':
        j['exam']='Computer-based test followed by group activities and interview. Open Appendix II under section 10 of the official notice for the exam scheme.|कंप्यूटर परीक्षा के बाद समूह गतिविधियाँ और साक्षात्कार। आधिकारिक विज्ञापन के खंड 10 में परिशिष्ट II खोलें।'
    if j['org']==1 and not j.get('syllabus'):
        j['lookup']='https://www.keralapsc.gov.in/syllabus1'

def registration(c,j):
    url=j.get('apply','')
    if not re.fullmatch(r'https://ibpsreg\.ibps\.in/\w+/',url): return
    j['direct']=False
    try:
        body=c.clean(c.page(url).get_text(' ',strip=True))
        def event(label):
            match=re.search(label+r' (\d{2}/\d{2}/\d{4})\s*\(?(\d{2}:\d{2} [AP]M)',body,re.I)
            if match:
                return c.datetime.strptime(' '.join(match.groups()),'%d/%m/%Y %I:%M %p').replace(tzinfo=c.IST)
        start=event('Commencement of online registration of application')
        end=event('Closure of registration of application')
        if end and start and start<end and end==c.datetime.fromisoformat(j['end']):
            j.update(direct=True,starts=start.isoformat())
    except Exception as exc:
        print('Unable to check registration',j['ref'],type(exc).__name__)

def enrich(c,data):
    for j in data['jobs']:
        complete(j)
        if data['health'].get(j['source']):registration(c,j)

# Section 11 gives the application address. Section 17 contains either
# the exam pattern alone or the pattern plus subjects in these scanned PDFs.
KOTWAL = {
    '17974169736247': ('nagpurcity',3,True),
    '17974128202986': ('Bhiwapur',4,True),
    '17974125899126': ('NagpurGramin',3,False),
    '17974119725283': ('Saoner',3,True),
    '17974117812601': ('Kalmeshwar',3,True),
    '17974115412081': ('Narkhed',3,False),
    '17974108215353': ('Katol',3,True),
    '17974121804985': ('Kuhi',3,False),
    '17974072533592': ('Umred',4,False),
    '17974063649521': ('Hingna',3,True),
}

def nagpur(j):
    key=j['pdf'].split('/')[-1].split('.')[0]
    if key not in KOTWAL or j.get('indexOnly'):return
    locality,page,subjects=KOTWAL[key]
    j.update(apply='https://kotwalbharti.in/'+locality,
             criteria='Class 4 pass or higher. Age 18–40 on the notice date before relaxation. Permanent residence in a village of the specified revenue area is required. Check the local residence documents, reservation and one-year age concession in the notice.|कम से कम कक्षा 4 पास। विज्ञापन की तारीख को आयु 18–40 वर्ष, छूट से पहले। संबंधित राजस्व क्षेत्र के गाँव में स्थायी निवास आवश्यक है। निवास प्रमाण, आरक्षण और एक वर्ष की आयु छूट के नियम देखें।',
             exam='Written test with 50 objective questions worth 2 marks each. See section 17.|लिखित परीक्षा में 50 वस्तुनिष्ठ प्रश्न, प्रत्येक 2 अंक का। खंड 17 देखें।')
    target=j['pdf']+'#page='+str(page)
    if subjects:
        j.update(syllabus=target,topics=['Marathi, general knowledge, current affairs, arithmetic, reasoning and district knowledge.|मराठी, सामान्य ज्ञान, समसामयिक घटनाएँ, अंकगणित, तर्कशक्ति और जिले की जानकारी।'])
    else:
        j.update(scheme=target,exam=j['exam'].replace('See section 17.', 'Section 17 gives the pattern only. Check for a separate syllabus.').replace('खंड 17 देखें।','खंड 17 में केवल परीक्षा प्रारूप है। अलग पाठ्यक्रम की जाँच करें।'))
