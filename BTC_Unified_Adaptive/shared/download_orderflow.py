"""Download public USD-M futures aggregate trades to local disk."""
import argparse,datetime as dt, pathlib,urllib.request,zipfile,hashlib
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--start',default='2026-11-01')
    p.add_argument('--end',default='2026-11-30')
    p.add_argument('--root',default=r'D:\Strategy\OrderFlow')
    a=p.parse_args()
    root=pathlib.Path(a.root)/'BTCUSDT'/'aggTrades'; root.mkdir(parents=True,exist_ok=True)
    day=dt.date.fromisoformat(a.start); end=dt.date.fromisoformat(a.end)
    total=(end-day).days+1
    if total<1: raise ValueError('Invalid date range')
    for i in range(total):
        name=f'BTCUSDT-aggTrades-{day}.zip'
        url='https://data.binance.vision/data/futures/um/daily/aggTrades/BTCUSDT/'+name
        dest=root/name; tmp=dest.with_suffix('.part')
        try:
            expected=urllib.request.urlopen(url+'.CHECKSUM',timeout=60).read().decode().split()[0]
            def digest(path):
                h=hashlib.sha256()
                with path.open('rb') as f:
                    for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
                return h.hexdigest()
            if not dest.exists() or digest(dest)!=expected:
                with urllib.request.urlopen(url,timeout=120) as src,tmp.open('wb') as out:
                    import shutil
                    shutil.copyfileobj(src,out,1024*1024)
                if digest(tmp)!=expected: raise ValueError('Checksum mismatch')
                with zipfile.ZipFile(tmp) as z:
                    if z.testzip(): raise ValueError('Corrupt archive')
                tmp.replace(dest)
            print(f'{i+1}/{total} ({100*(i+1)/total:.1f}%) {name}',flush=True)
        except Exception as e:
            tmp.unlink(missing_ok=True)
            print(f'FAILED {name}: {e}',flush=True)
            raise
        day+=dt.timedelta(days=1)
if __name__=='__main__': main()
