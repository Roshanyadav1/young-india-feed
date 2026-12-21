import unittest
from unittest.mock import patch
import collector as c

class Checks(unittest.TestCase):
    def test_sources(self):
        self.assertEqual(c.link(c.KE,'/notice.pdf'),c.KE+'notice.pdf')
        for path in ('//fake.invalid/','https://www.upsc.gov.in@bad.com/x','javascript:foo'):
            with self.assertRaises(ValueError): c.link(c.KE,path)
    def test_section(self):
        self.assertIn('Diploma',c.sections('6. Age limit: 18–40 7. Qualification: Diploma 8. Mode of selection'))
        self.assertIn('SSLC',c.sections('8. Qualifications SSLC with 5 years of experience Note: read'))
        self.assertEqual(c.sections('No recognised heading'),'')
    def test_railway_dates(self):
        end=c.closing_date('Closing date for Submission of Online Application 13.11.2026 (23:59 hours)')
        self.assertEqual(end.isoformat(),'2026-11-13T23:59:00+05:30')
        self.assertIsNone(c.closing_date('Opening date 13.11.2026'))
        self.assertEqual(c.rail_post('NTPC (Under Graduate)'),'NTPC (Under Graduate)')
        self.assertEqual(c.rail_post('Station Master'),'Station Master')
    def test_ssc_without_notice_file(self):
        later=(c.NOW+c.timedelta(days=9)).isoformat()
        exam=dict(id='x',examId='e',examCode='CGL',examYear='2027',examName='Combined Graduate Level Examination',
                  applicationStartDate='2026-01-01',applicationEndDate=later,isActive=True,attachments=[])
        with patch.object(c,'ssc_api',side_effect=[[],[exam]]):
            jobs,_=c.ssc()
        self.assertEqual((jobs[0]['pdf'],jobs[0]['apply']),(c.SSC,c.SSC))
        self.assertIn('official SSC portal',jobs[0]['extra'])
    def test_railway_rows(self):
        html='<table><tr class="publicR"><td>1</td><td>09/2026</td><td>Notification</td><td>Detailed notice</td><td>05-11-2026</td><td><select><option value="/-/image/a.pdf/x">English</option></select></td></tr></table>'
        title,day,url=c.rail_rows(html)[0]
        self.assertEqual((title,str(day),url),('Detailed notice','2026-11-05',c.RR+'-/image/a.pdf/x'))
    def test_written_dates(self):
        for text in ('May 19, 2026','19 th May 2026','19 MAY 26','19.05.2026','May 19,2026'):
            self.assertEqual(c.read_date(text).date().isoformat(),'2026-05-19',text)
        self.assertIsNone(c.read_date('to be announced'))
    def test_home_check_is_kept_for_two_days(self):
        def ssc(): raise ValueError('blocked')
        def kerala(): return [],[]
        for hours,kept in ((3,True),(60,False)):
            checked=(c.NOW-c.timedelta(hours=hours)).isoformat()
            with patch.object(c,'boards',[ssc,kerala]):
                health=c.collect({'health':{'ssc':checked}})['health']
            self.assertEqual(health['ssc'],checked if kept else None)
    def test_outage(self):
        def upsc(): raise ValueError('unavailable')
        def kerala(): return [],[]
        old={'id':'old','source':'upsc','end':(c.NOW+c.timedelta(days=1)).isoformat()}
        with patch.object(c,'boards',[upsc,kerala]):
            result=c.collect({'jobs':[old]})
            self.assertEqual(result['jobs'],[old])
            self.assertIsNone(result['health']['upsc'])
        with patch.object(c,'boards',[upsc]):
            with self.assertRaises(RuntimeError): c.collect({})
