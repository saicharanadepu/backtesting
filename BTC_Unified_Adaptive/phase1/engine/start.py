import sys,subprocess,traceback,zipfile,tempfile,re
from pathlib import Path

def combine(paths,dest):
    import pandas as pd
    cols='timestamp open high low close volume'.split()
    def parse(f):
        a=pd.read_csv(f,header=None,usecols=range(6),dtype=str,encoding='utf-8-sig')
        header=[re.sub('[^a-z0-9]','',str(v).lower()) for v in a.iloc[0]]
        if header[0] in ('timestamp','opentime','time','datetime','date'):
            if header[1:]!=cols[1:]:raise ValueError('Expected timestamp,open,high,low,close,volume')
            a=a.iloc[1:].copy()
        a.columns=cols
        t=a.timestamp
        if t.str.isnumeric().all():
            unit={10:'s',13:'ms',16:'us',19:'ns'}[len(t.iloc[0])]
            a.timestamp=pd.to_datetime(t.astype('int64'),unit=unit,utc=True)
        else:a.timestamp=pd.to_datetime(t,utc=True,format='mixed')
        for c in cols[1:]:a[c]=pd.to_numeric(a[c])
        return a
    frames=[]
    for p in paths:
        print('Reading',p)
        if p.suffix.lower()=='.zip':
            with zipfile.ZipFile(p) as z:
                names=[n for n in z.namelist() if n.lower().endswith('.csv') and not n.startswith('__MACOSX')]
                if not names:raise ValueError('No CSV files inside '+p.name)
                for n in names:
                    with z.open(n) as f:frames.append(parse(f))
        else:frames.append(parse(p))
    a=pd.concat(frames,ignore_index=True).drop_duplicates().sort_values('timestamp')
    bad=a.timestamp.diff().iloc[1:].ne(pd.Timedelta(minutes=1))
    if bad.any():raise ValueError('Gap or conflicting duplicate near '+str(a.timestamp.loc[bad.idxmax()]))
    if a.timestamp.isna().any() or not a.timestamp.eq(a.timestamp.dt.floor('min')).all():raise ValueError('Expected UTC minute opens')
    print(len(a),'minutes',a.timestamp.iloc[0],a.timestamp.iloc[-1])
    a.to_csv(dest,index=False)

def main():
    paths=sys.argv[1:]
    if not paths:
        import tkinter as tk
        from tkinter.filedialog import askopenfilenames
        root=tk.Tk()
        root.withdraw()
        paths=askopenfilenames(parent=root,title='Select BTC 1m files together or one V174 report ZIP',filetypes=[('Candles or report','*.csv *.zip')])
        root.destroy()
    if not paths:raise ValueError('No files selected')
    paths=list(map(Path,paths))
    print('Python',sys.version,'Selected',len(paths))
    report=False
    if len(paths)==1 and paths[0].suffix.lower()=='.zip':
        with zipfile.ZipFile(paths[0]) as z:report=any(n.endswith('blind_review__15.csv') for n in z.namelist())
    def call(*args):
        with subprocess.Popen([sys.executable,'-u',*args],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace') as proc:
            for line in proc.stdout:print(line,end='')
            if proc.wait():raise RuntimeError('Process exited with code '+str(proc.returncode))
    call('-m','pip','install','--disable-pip-version-check','--only-binary=:all:','pandas==2.2.3','numpy==2.3.5')
    if report:call('final_run.py',str(paths[0]))
    else:
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/'BTC_1m.csv'
            combine(paths,dest)
            call('final_run.py',str(dest))

if __name__=='__main__':
    with open('RUN_FINAL.log','a',encoding='utf8') as log:
        class Tee:
            def write(self,s):
                log.write(s)
                log.flush()
                sys.__stdout__.write(s)
            def flush(self):log.flush()
        sys.stdout=Tee()
        try:main()
        except Exception:
            traceback.print_exc(file=sys.stdout)
            sys.exit(1)
        finally:sys.stdout=sys.__stdout__
