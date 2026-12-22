"""Split the public snapshot into small files the phone can cache one by one.

index.json lists the parts. A part is named by its content, so an unchanged state
is not downloaded again. feed.json stays within the limits of older app builds.
"""
import hashlib
import json
from collections import Counter
from pathlib import Path

# Android cannot read back a stored row much above 2 MB, so keep well under it.
PART_BYTES = 900_000
# Limits built into app versions that only read feed.json.
OLD_JOBS, OLD_UPDATES, OLD_CHARS = 3000, 1000, 1_900_000

def pack(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode()

def split(data):
    """Return the index and a mapping of file name to bytes."""
    stamps = Counter(j['seen'] for j in data['jobs'])
    seen = stamps.most_common(1)[0][0] if stamps else data['generated']
    groups = {}
    for field in ('jobs', 'updates'):
        for row in sorted(data[field], key=lambda r: r['id']):
            # The usual check time lives in the index, so parts stay unchanged.
            if field == 'jobs' and row['seen'] == seen:
                row = {k: v for k, v in row.items() if k != 'seen'}
            groups.setdefault(row.get('region') or 'IN', []).append((field, row))
    files = {}
    listed = []
    for region, rows in sorted(groups.items()):
        chunks = [[]]
        size = 0
        for field, row in rows:
            length = len(pack(row)) + 1
            if chunks[-1] and size + length > PART_BYTES:
                chunks.append([])
                size = 0
            chunks[-1].append((field, row))
            size += length
        for number, chunk in enumerate(chunks):
            body = pack({field: [r for f, r in chunk if f == field] for field in ('jobs', 'updates')})
            name = f'parts/{region}-{number}-{hashlib.sha256(body).hexdigest()[:16]}.json'
            files[name] = body
            listed.append(name)
    index = {k: v for k, v in data.items() if k not in ('version', 'jobs', 'updates')}
    index.update(version=2, seen=seen, parts=listed, jobCount=len(data["jobs"]), updateCount=len(data["updates"]))
    return index, files

def fallback(data):
    """Trim for older builds, keeping the soonest deadlines and newest updates."""
    jobs = sorted(data['jobs'], key=lambda j: j['end'])[:OLD_JOBS]
    updates = data['updates'][:OLD_UPDATES]
    while True:
        out = {**data, 'jobs': jobs, 'updates': updates}
        if len(pack(out).decode()) <= OLD_CHARS or not (jobs or updates):
            return out
        jobs = jobs[:int(len(jobs) * .9)]
        updates = updates[:int(len(updates) * .9)]

def build(data, site):
    site = Path(site)
    (site / 'parts').mkdir(parents=True, exist_ok=True)
    index, files = split(data)
    for name, body in files.items():
        (site / name).write_bytes(body)
    (site / 'index.json').write_bytes(pack(index))
    (site / 'feed.json').write_bytes(pack(fallback(data)))

def merge(site):
    """Rebuild the full snapshot from a published site."""
    site = Path(site)
    index = json.loads((site / 'index.json').read_bytes())
    data = {k: v for k, v in index.items() if k not in ('version', 'seen', 'parts','jobCount','updateCount')}
    data.update(version=1, jobs=[], updates=[])
    for name in index['parts']:
        part = json.loads((site / name).read_bytes())
        data['jobs'] += [{'seen': index['seen'], **j} for j in part['jobs']]
        data['updates'] += part['updates']
    data['updates'].sort(key=lambda n: n['date'], reverse=True)
    return data
