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
