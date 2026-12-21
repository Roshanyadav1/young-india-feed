import unittest
from datetime import datetime, timedelta
from unittest.mock import patch
from bs4 import BeautifulSoup
import collector as c
import regional as r

reg = r.REGIONS[0]
url = reg['pages'][0]

class RegionalTests(unittest.TestCase):
    def test_district_notices(self):
        def row(title, path):
            return (f'<tr><td>{title}</td><td></td><td>12/12/2026</td>'
                    f'<td>27/12/2026</td><td><a href="{path}">PDF</a></td></tr>')
        host = 'https://cdn.s3waas.gov.in/'
        html = '<title>Recruitment</title><table>' + ''.join([
            row('Recruitment of office assistants', host+'a.pdf'),
            row('Results for recruitment of clerks', host+'b.pdf'),
            row('Recruitment of staff', 'https://bad.invalid/x.pdf')
        ]) + '</table>'
        with patch.object(c,'NOW',datetime(2026,12,21,tzinfo=c.IST)), patch.object(
                c,'page',return_value=BeautifulSoup(html,'html.parser')):
            jobs, news = r.read(c,reg,11,url)
        self.assertEqual(len(jobs),1)
        self.assertTrue(jobs[0]['indexOnly'])
        self.assertEqual([n['url'] for n in news],[host+'a.pdf',host+'b.pdf'])

    def test_outage_keeps_only_unexpired_listings(self):
        source = 'region-'+reg['code']+'-'+c.uid(url)[:8]
        data = dict(jobs=[],updates=[],health={})
        old = {'jobs':[dict(source=source,id=str(n),end=(c.NOW+timedelta(days=n)).isoformat()) for n in (-1,1)]}
        with patch.object(r,'REGIONS',[dict(reg,pages=[url])]), patch.object(c,'page',side_effect=TimeoutError):
            r.extend(c,data,old)
        self.assertIsNone(data['health'][source])
        self.assertEqual([j['id'] for j in data['jobs']],['1'])
