"""Incremental Binance USD-M BTCUSDT archive updater. Standard library only."""
import argparse, csv, datetime as dt, hashlib, io, pathlib, re, shutil, urllib.request, urllib.error, zipfile, time
BASE='https://data.binance.vision/data/futures/um'
FIRST=dt.date(2019,9,8)
UTC=dt.timezone.utc

def dates(a,b):
    while a<=b:
        yield a; a+=dt.timedelta(days=1)

def coverage(root,tf):
    # Inspect archive names AND actual candle timestamps; never assume a ZIP's name proves coverage.
    counts={}; expected=86400//{'1m':60,'5m':300,'15m':900,'1h':3600,'4h':14400,'1d':86400}[tf]
    step=86400//expected
    masks={}
    def scan(f):
        for row in csv.reader(f):
            try:
                t=int(row[0]); t=t//1000000 if t>=10**15 else t//1000 if t>=10**12 else t
                if t<1560000000 or t>2000000000 or t%step: continue
                day,sec=divmod(t,86400)
                masks[day]=masks.get(day,0)|(1<<(sec//step))
            except (ValueError,IndexError): continue
    candidates=list((root/tf).rglob('*')) if (root/tf).exists() else []
    candidates += [p for p in root.glob('*.zip') if re.match(r'^'+tf+r'(?:\s|\.|$)',p.name,re.I)]
    for p in candidates:
        if not p.is_file(): continue
        try:
            if p.suffix.lower()=='.csv':
                with p.open(encoding='utf-8-sig',errors='replace',newline='') as f: scan(f)
            elif p.suffix.lower()=='.zip':
                with zipfile.ZipFile(p) as z:
                    for n in z.namelist():
                        if n.lower().endswith('.csv'):
                            with z.open(n) as f: scan(io.TextIOWrapper(f,encoding='utf-8-sig',errors='replace'))
                        elif n.lower().endswith('.zip'):
                            with z.open(n) as f,zipfile.ZipFile(io.BytesIO(f.read())) as inner:
                                for m in inner.namelist():
                                    if m.lower().endswith('.csv'):
                                        with inner.open(m) as g: scan(io.TextIOWrapper(g,encoding='utf-8-sig',errors='replace'))
        except (OSError,zipfile.BadZipFile) as e: print('Unreadable existing file:',p,e,flush=True)
    return {dt.date(1970,1,1)+dt.timedelta(days=k) for k,v in masks.items() if v.bit_count()==expected}

def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def download(url,p):
    tmp=p.with_suffix('.part'); marker=p.with_suffix('.sha256')
    if p.exists() and marker.exists() and digest(p)==marker.read_text().strip(): return 'existing'
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url+'.CHECKSUM',timeout=45) as f: expected=f.read().decode().split()[0]
            if not p.exists() or digest(p)!=expected:
                with urllib.request.urlopen(url,timeout=120) as f,tmp.open('wb') as out: shutil.copyfileobj(f,out,1024*1024)
                if digest(tmp)!=expected: raise ValueError('Checksum mismatch')
                with zipfile.ZipFile(tmp) as z:
                    if z.testzip(): raise ValueError('Corrupt ZIP')
                tmp.replace(p)
            marker.write_text(expected); return 'verified'
        except urllib.error.HTTPError as e:
            if e.code==404: return 'not published / unavailable'
            if attempt==2: return f'ERROR {e}'
        except (OSError,ValueError,zipfile.BadZipFile) as e:
            if attempt==2: return f'ERROR {e}'
        finally: tmp.unlink(missing_ok=True)
        time.sleep(2**attempt)

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--root',default=r'D:\Strategy\data'); p.add_argument('--start',default='2010-01-01'); p.add_argument('--end',default=None); p.add_argument('--frames',nargs='+',choices=['1m','5m','15m','1h','4h','1d'],default=['1m']); p.add_argument('--trades',action='store_true'); p.add_argument('--trades-only',action='store_true'); a=p.parse_args()
    root=pathlib.Path(a.root); root.mkdir(parents=True,exist_ok=True)
    today=dt.datetime.now(UTC).date(); start=max(FIRST,dt.date.fromisoformat(a.start)); end=min(today-dt.timedelta(days=1),dt.date.fromisoformat(a.end) if a.end else today)
    print('Futures archive range:',start,end,'UTC; current incomplete day excluded',flush=True)
    if end<start: return
    jobs=[]
    if not a.trades_only:
        for tf in a.frames:
            print('Scanning existing',tf,'files...',flush=True); have=coverage(root,tf); folder=root/tf; folder.mkdir(exist_ok=True)
            print(tf,'complete existing days:',len(have),flush=True)
            for day in dates(start,end):
                if day not in have:
                    name=f'BTCUSDT-{tf}-{day}.zip'; jobs.append((f'{BASE}/daily/klines/BTCUSDT/{tf}/{name}',folder/name))
    if a.trades or a.trades_only:
        folder=root/'orderflow'/'BTCUSDT'/'aggTrades'; folder.mkdir(parents=True,exist_ok=True)
        for day in dates(start,end):
            name=f'BTCUSDT-aggTrades-{day}.zip'; jobs.append((f'{BASE}/daily/aggTrades/BTCUSDT/{name}',folder/name))
    failures=[]
    for i,(url,dest) in enumerate(jobs,1):
        result=download(url,dest); print(f'{i}/{len(jobs)} {100*i/len(jobs):.1f}% {dest.name}: {result}',flush=True)
        if result not in ('existing','verified'): failures.append((dest.name,result))
    with (root/'btc_download_missing.csv').open('w',newline='') as f:
        w=csv.writer(f); w.writerow(['file','status']); w.writerows(failures)
    print('Finished. Missing/unavailable:',len(failures),'of',len(jobs),'requested archives. Rerun to retry.',flush=True)
if __name__=='__main__': main()
