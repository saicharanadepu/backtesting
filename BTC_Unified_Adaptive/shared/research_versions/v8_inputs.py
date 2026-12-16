"""Causal auxiliary features. No synthetic order flow or network requests."""
import os, json
from pathlib import Path
import numpy as np
import pandas as pd

def lower_features(base, frame, step):
    out=pd.DataFrame({'signal_at':frame.timestamp})
    out['ltf_momentum']=np.nan
    if base is None or len(base)<2: return out
    s=int(base.timestamp.diff().dropna().median())
    if s>=step or step%s: return out
    x=base.sort_values('timestamp').copy()
    x['available']=x.timestamp+s
    x['ltf_momentum']=x.close.pct_change(3).where(x.timestamp.diff(3).eq(3*s))
    return pd.merge_asof(out.drop(columns='ltf_momentum').assign(available=out.signal_at+step),x[['available','ltf_momentum']],on='available',direction='backward',tolerance=0).drop(columns='available')

def footprint(frame,step,check_cancel=lambda:None):
    import zipfile, re, datetime
    out=pd.DataFrame({'signal_at':frame.timestamp,'footprint_ratio':np.nan,'footprint_imbalance':np.nan})
    explicit=os.environ.get('BTC_TRADE_FILE')
    root=Path(os.environ.get('BTC_ORDERFLOW_DIR',str(Path(__file__).resolve().parents[1]/'dependency_data'/'OrderFlow')))
    manifest=os.environ.get('BTC_ORDERFLOW_MANIFEST')
    selection=Path(manifest).read_text(encoding='utf-8') if manifest else os.environ.get('BTC_ORDERFLOW_FILES')
    paths=[Path(p) for p in json.loads(selection)] if selection is not None else [Path(explicit)] if explicit else sorted(root.rglob('*')) if root.exists() else []
    paths=[p for p in paths if p.is_file() and p.suffix.lower() in ('.zip','.csv') and (selection is not None or explicit or ('btcusdt' in p.name.lower() and 'aggtrades' in p.name.lower()))]
    if selection is None and not paths and not explicit and Path('data/BTCUSDT_trades.csv').is_file(): paths=[Path('data/BTCUSDT_trades.csv')]
    lo=int(frame.timestamp.min()); hi=int(frame.timestamp.max())+step
    # Prefer daily archives; do not mix monthly and daily copies.
    daily=[p for p in paths if re.search(r'\d{4}-\d{2}-\d{2}',p.name)]
    if daily: paths=daily
    seen=set(); levels={}; errors=[]; used=[]
    def consume(stream):
        for c in pd.read_csv(stream,header=None,chunksize=200000,low_memory=False):
            check_cancel()
            if c.shape[1]==4: t,p,q,m=(c[i] for i in range(4))
            elif c.shape[1] in (7,8): p,q,t,m=(c[i] for i in (1,2,5,6))
            else: raise ValueError('Unsupported trade column count')
            t=pd.to_numeric(t,errors='coerce'); t=t.where(t<1e14,t/1e6); t=t.where(t<1e11,t/1000)
            p=pd.to_numeric(p,errors='coerce'); q=pd.to_numeric(q,errors='coerce'); m=m.astype(str).str.lower().map({'true':1,'false':0,'1':1,'0':0})
            v=t.ge(lo)&t.lt(hi)&p.gt(0)&q.gt(0)&m.notna()
            x=pd.DataFrame({'bucket':(t[v]//step)*step,'price':p[v],'buy':q[v]*(1-m[v]),'sell':q[v]*m[v]})
            for (b,price),a in x.groupby(['bucket','price'])[['buy','sell']].sum().iterrows():
                k=(int(b),float(price)); old=levels.get(k,(0.,0.)); levels[k]=(old[0]+a.buy,old[1]+a.sell)
    # Process one archive at a time; aggregate price levels before moving on.
    aggregates=[]
    for path in paths:
        check_cancel(); key=path.stem.lower()
        if key in seen: continue
        seen.add(key)
        match=re.search(r'\d{4}-\d{2}-\d{2}',path.name)
        if match:
            day=pd.Timestamp(match.group(),tz='UTC').timestamp()
            if day>=hi or day+86400<=lo: continue
        levels.clear()
        try:
            if path.suffix.lower()=='.zip':
                with zipfile.ZipFile(path) as z:
                    members=[n for n in z.namelist() if n.lower().endswith('.csv')]
                    if len(members)!=1: raise ValueError('Expected one CSV per archive')
                    with z.open(members[0]) as f: consume(f)
            else: consume(path)
        except (OSError,ValueError,zipfile.BadZipFile,pd.errors.ParserError) as e:
            errors.append({'file':str(path),'error':str(e)}); continue
        used.append(str(path))
        if levels:
            x=pd.DataFrame([(b,p,a,z) for (b,p),(a,z) in levels.items()],columns=['signal_at','price','buy','sell'])
            x['imbalance']=np.sign(x.buy-x.sell)*((x.buy-x.sell).abs()>=.5*(x.buy+x.sell))
            aggregates.append(x.groupby('signal_at').agg(buy=('buy','sum'),sell=('sell','sum'),imb=('imbalance','sum'),n=('imbalance','size')))
    if aggregates:
        g=pd.concat(aggregates).groupby(level=0).sum(); g['footprint_ratio']=(g.buy-g.sell)/(g.buy+g.sell); g['footprint_imbalance']=g.imb/g.n
        out=out[['signal_at']].merge(g[['footprint_ratio','footprint_imbalance']],on='signal_at',how='left')
    out.attrs['coverage']={'root':str(root),'files_used':used,'errors':errors,'covered_bars':int(out.footprint_ratio.notna().sum()),'requested_bars':len(out),'market':'Verify candle market matches archive market; filename alone cannot establish this.','note':'Observed bars are not proof of complete trade coverage.'}
    return out
