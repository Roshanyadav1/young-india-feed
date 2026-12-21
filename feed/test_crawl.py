import unittest
from unittest.mock import patch
from datetime import date
import collector as c
import crawl
import reader

def html(s):
    return c.BeautifulSoup(s,'html.parser')

class CrawlTests(unittest.TestCase):
    def test_rollover(self):
        seed='https://apsc.nic.in/advt_2026.php'
        self.assertEqual(crawl.annual(seed,date(2029,1,2)),['https://apsc.nic.in/advt_2029.php','https://apsc.nic.in/advt_2028.php'])
        self.assertEqual(crawl.annual(seed,date(2029,7,1)),['https://apsc.nic.in/advt_2029.php'])

    def test_new_rbi_registration(self):
        listing=html('<table><tr><td>Dec 01, 2029</td></tr><tr><td class="link2"><a href="bs_viewcontent.aspx?Id=9012">Recruitment of Officers</a></td></tr></table>')
        notice=html('<a href="https://ibpsreg.ibps.in/rbi2029/">Register</a>')
        form=html('Closure of registration of application 14/12/2029 03:30 PM')
        with patch.object(c,'NOW',c.datetime(2029,12,3,tzinfo=c.IST)),patch.object(c,'page',side_effect=[listing,notice,form]):
            jobs,updates=c.rbi()
        self.assertEqual(jobs[0]['end'],'2029-12-14T15:30:00+05:30')
        self.assertEqual(updates[0]['date'],'2029-12-01')
        with patch.object(c,'NOW',c.datetime(2029,12,16,tzinfo=c.IST)),patch.object(c,'page',side_effect=[listing,notice,form]):
            self.assertFalse(c.rbi()[0])

    def test_discovery_does_not_follow_other_hosts(self):
        page=html('<a href="https://www.ibps.in/recruitment/">Recruitment</a><a href="/recruitment/">Vacancies</a>')
        self.assertEqual(list(crawl.candidates(c,c.UP,page)),[c.UP+'recruitment/'])

    def test_recover_moved_page_and_stop_pagination_loop(self):
        seed='https://nagpur.gov.in/notice_category/recruitment/'
        reg=dict(code='MH',pages=[seed])
        home=html('<a href="/new-recruitment/">Recruitment</a>')
        first=html('<a rel="next" href="/new-recruitment/page/2/">Next</a>')
        second=html('<a rel="next" href="/new-recruitment/">Next</a>')
        with patch.object(c,'page',side_effect=[TimeoutError(),home,first,second]):
            jobs,_=crawl.read_index(c,lambda a,b,d,u,s:([u],[]),reg,12,seed)
        self.assertEqual(len(jobs),2)

    def test_all_four_fields_with_page_evidence(self):
        text="""Essential qualifications: Diploma in civil engineering.
Syllabus: mathematics, general knowledge and reasoning.
Last date for applications: 31/12/2029
Exam 02/02/2030
Apply online: https://example.invalid/job"""
        hits=reader.extract(text,2,'ocr',date(2029,12,1))
        self.assertEqual({v['kind'] for v in hits},{'deadline','eligibility','application','syllabus'})
        self.assertTrue(all(h['page']==2 and h['origin']=='ocr' for h in hits))
        self.assertFalse(any('https://' in h['text'] for h in hits))

    def test_ambiguous_dates_are_not_promoted(self):
        today=date(2029,12,1)
        for dt in ['31/02/2029','31/12/2026','02/12/2029 or 03/12/2029']:
            self.assertFalse(reader.extract('Closing date '+dt,1,'ocr',today))
        self.assertEqual(reader.extract('अंतिम मुदत ३१/१२/२०२९',2,'ocr',today)[0]['text'],'31 Dec 2029')
