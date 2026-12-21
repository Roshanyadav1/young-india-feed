import json
import tempfile
import unittest
from pathlib import Path
import split

def snapshot(count, seen='2026-12-21T09:00:00+05:30'):
    jobs = [dict(id=f'j{n}', title='भर्ती ' * 20, end=f'2027-01-{1 + n % 28:02}T00:00:00+05:30',
                 criteria='योग्यता ' * 40, seen=seen, **({'region': 'UP'} if n % 2 else {}))
            for n in range(count)]
    updates = [dict(id=f'u{n}', title='Notice', date='2026-12-01', region='UP') for n in range(1500)]
    return dict(version=1, generated=seen, health={'upsc': seen}, jobs=jobs, updates=updates)

class SplitTests(unittest.TestCase):
    def test_round_trip_of_5000_jobs(self):
        data = snapshot(5000)
        with tempfile.TemporaryDirectory() as site:
            split.build(data, site)
            back = split.merge(site)
            self.assertEqual(sorted(j['id'] for j in back['jobs']), sorted(j['id'] for j in data['jobs']))
            self.assertEqual(len(back['updates']), 1500)
            self.assertTrue(all(j['seen'] == data['generated'] for j in back['jobs']))
            for path in Path(site, 'parts').iterdir():
                self.assertLessEqual(path.stat().st_size, split.PART_BYTES + 100)
            old = json.loads(Path(site, 'feed.json').read_text())
            self.assertLessEqual(len(Path(site, 'feed.json').read_text()), split.OLD_CHARS)
            self.assertLessEqual(len(old['updates']), split.OLD_UPDATES)
            self.assertTrue(old['jobs'])

    def test_new_check_time_alone_keeps_part_names(self):
        first = split.split(snapshot(20))[1]
        later = split.split(snapshot(20, '2026-12-21T15:00:00+05:30'))[1]
        self.assertEqual(first.keys(), later.keys())

    def test_small_feed_is_not_trimmed(self):
        data = snapshot(10)
        data['updates'] = data['updates'][:5]
        self.assertEqual(split.fallback(data)['jobs'].__len__(), 10)
