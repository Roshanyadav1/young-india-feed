from unittest import TestCase
from unittest.mock import patch
from bs4 import BeautifulSoup
import collector as c
import details
import regional

class DetailTests(TestCase):
    def test_registration_dates(self):
        j=dict(apply='https://ibpsreg.ibps.in/test/',end='2027-01-02T17:00:00+05:30',ref='test')
        page=BeautifulSoup('Commencement of online registration of application 19/12/2026 08:00 AM Closure of registration of application 02/01/2027 05:00 PM','html.parser')
        with patch.object(c,'page',return_value=page):
            details.registration(c,j)
            self.assertTrue(j['direct'])
            j['end']='2027-01-02T18:00:00+05:30'
            details.registration(c,j)
            self.assertFalse(j['direct'])

    def test_district_forms_and_deadline(self):
        url='https://nagpur.gov.in/notice_category/recruitment/'
        html="""<title>Recruitment</title><table><tr><td>Recruitment of Kotwal for Nagpur</td>
        <td>Online applications are invited from eligible candidates from 16/12/2026 to 31/12/2026
        <a href="https://kotwalbharti.in/Nagpur">Apply</a></td>
        <td>16/12/2026</td><td>31/12/2026</td><td>
        <a href="https://cdn.s3waas.gov.in/job.pdf">View</a>
        <a href="https://fake.invalid/f.pdf">Application Form</a>
        <a href="https://cdn.s3waas.gov.in/form.pdf">Application Form</a></td></tr></table>"""
        def parse(page):
            with patch.object(c,'NOW',c.datetime(2026,12,21,tzinfo=c.IST)),patch.object(c,'page',return_value=BeautifulSoup(page,'html.parser')):
                j=regional.read(c,{'code':'MH'},12,url)[0][0]
                details.complete(j)
                return j
        job=parse(html)
        self.assertEqual(job['paperForm'],'https://cdn.s3waas.gov.in/form.pdf')
        self.assertEqual(job['apply'],'https://kotwalbharti.in/Nagpur')
        self.assertFalse(job['indexOnly'])
        self.assertEqual(parse(html.replace('to 31','to 29'))['apply'],'')
        self.assertEqual(parse(html.replace('.in/Nagpur','.in.evil.invalid/Nagpur'))['apply'],'')

    def test_notice_overrides_mislabeled_district_link(self):
        j=dict(pdf='https://cdn.s3waas.gov.in/17974125899126.pdf',ref='Nagpur',region='MH',org=27,apply='https://kotwalbharti.in/Bhiwapur')
        details.complete(j)
        self.assertEqual(j['apply'],'https://kotwalbharti.in/NagpurGramin')
        self.assertNotIn('syllabus',j)
        self.assertTrue(j['scheme'].endswith('#page=3'))
