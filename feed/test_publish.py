import json
from datetime import date
from pathlib import Path
import unittest
import check_public, reader, split

class Publication(unittest.TestCase):
    def setUp(self):
        self.feed=json.loads(Path(__file__).with_name('public').joinpath('feed.json').read_bytes())

    def test_reused_checks_cannot_pass_quorum(self):
        self.feed['checkedAt']='2020-01-01T00:00:00+05:30'
        with self.assertRaisesRegex(ValueError,'half'):
            check_public.check(self.feed,None)

    def test_index_counts_match_full_catalogue(self):
        index,_=split.split(self.feed)
        self.assertEqual(index['jobCount'],len(self.feed['jobs']))
        self.assertEqual(index['updateCount'],len(self.feed['updates']))

    def test_regional_ocr_dates_stay_evidence(self):
        for label in ['അവസാന തീയതി','ಕೊನೆಯ ದಿನಾಂಕ','ଶେଷ ତାରିଖ','ਆਖਰੀ ਮਿਤੀ']:
            hits=reader.extract(label+' 31/12/2026',3,'ocr',date(2026,12,22))
            self.assertEqual(hits,[dict(kind='deadline',page=3,text='31 Dec 2026',origin='ocr')])
