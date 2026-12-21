"""Install pinned OCR models, verifying downloaded bytes before use."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import hashlib, requests, os
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

ROOT=Path(__file__).resolve().parent
DEST=ROOT/'.cache'/'models'

def install(line):
    digest,name=line.split()
    target=DEST/name
    if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest()==digest:return
    url='https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/'+name
    with requests.Session() as session:
        session.mount('https://',HTTPAdapter(max_retries=Retry(total=2,backoff_factor=1)))
        res=session.get(url,timeout=(15,120))
        res.raise_for_status()
        if hashlib.sha256(res.content).hexdigest()!=digest:raise ValueError('Model digest mismatch: '+name)
        tmp=target.with_suffix('.tmp')
        tmp.write_bytes(res.content)
        os.replace(tmp,target)

if __name__=='__main__':
    DEST.mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(3) as pool:list(pool.map(install,(ROOT/'models.sha256').read_text().splitlines()))
