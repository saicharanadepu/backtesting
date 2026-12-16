"""V1.22.1: causal classical Dow classification, independent by scale."""
import pandas as pd
import numpy as np
from phase122_persistent import persistent
from phase122_lifecycle import lifecycle
from phase121 import detect, swing_bars, TIMEFRAMES
from concurrent.futures import ThreadPoolExecutor, as_completed
METHODS=('E_displacement','J_quality_regime','O_weighted_recovery')
def classify(b, swings, scale):
    s=swings[swings.scale==scale].sort_values(['confirmed_at','pivot_close','side'])
    events=list(s.itertuples(index=False)); j=0; levels={}; labels={}; rows=[]; origin=None; previous=None
    for t in b.index:
        while j<len(events) and events[j].confirmed_at<=t:
            e=events[j]; j+=1
            if e.side in levels and e.pivot_close<=levels[e.side].pivot_close: continue
            old=levels.get(e.side); levels[e.side]=e
            if old is not None:
                d=e.price-old.price; labels[e.side]='EQUAL' if abs(d)<=abs(e.price)*.0001 else ('HH' if d>0 else 'LH') if e.side=='high' else ('HL' if d>0 else 'LL')
        h,l=labels.get('high'),labels.get('low')
        state='insufficient' if h is None or l is None else 'bullish' if (h,l)==('HH','HL') else 'bearish' if (h,l)==('LH','LL') else 'sideways' if 'EQUAL' in (h,l) else 'transitional'
        if state!=previous: origin=t; previous=state
        rows.append((t,state,h,l,levels['high'].price if 'high' in levels else np.nan,levels['low'].price if 'low' in levels else np.nan,origin))
    return pd.DataFrame(rows,columns=['time','trend','high_label','low_label','last_high','last_low','state_since'])
def run(data,start,end,tfs,methods,progress):
    m=data[['timestamp','open','high','low','close','volume']].sort_values('timestamp'); m=m[(m.timestamp>=start.timestamp()-180*86400)&(m.timestamp<end.timestamp())].copy()
    if m.empty or m.timestamp.iloc[0]>start.timestamp() or m.timestamp.iloc[-1]!=end.timestamp()-60 or not m.timestamp.diff().dropna().eq(60).all(): raise ValueError('Continuous minute data through selected end required')
    if not np.isfinite(m.to_numpy()).all() or (m.low<=0).any() or (m.high<m[['open','close','low']].max(axis=1)).any() or (m.low>m[['open','close','high']].min(axis=1)).any(): raise ValueError('Invalid candles')
    m.index=pd.to_datetime(m.pop('timestamp'),unit='s',utc=True); frames={tf:swing_bars(m,tf) for tf in tfs}; del m
    def job(tf,method):
        b=frames[tf]; cut=len(b)//2
        if cut<16 or not (b.index>start).any(): raise ValueError(f'{tf}: insufficient complete candles')
        s=detect(b,method); short=detect(b.iloc[:cut],method); result=[]
        for scale in ('major','minor'):
            x=classify(b,s,scale); y=classify(b.iloc[:cut],short,scale); pd.testing.assert_frame_equal(x.iloc[:cut].reset_index(drop=True),y,check_dtype=False)
            p=persistent(b,x); q=persistent(b.iloc[:cut],y); pd.testing.assert_frame_equal(p.iloc[:cut].reset_index(drop=True),q,check_dtype=False)
            l=lifecycle(b,x,s,scale); k=lifecycle(b.iloc[:cut],y,short,scale); pd.testing.assert_frame_equal(l.iloc[:cut].reset_index(drop=True),k,check_dtype=False)
            for model,table in [('classical',x),('persistent',p),('lifecycle',l)]:
                table=table[(table.time>start)&(table.time<=end)].copy(); table['tf']=tf; table['method']=method; table['scale']=scale; table['model']=model; result.append(table)
        return pd.concat(result,ignore_index=True)
    out=[]
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs={pool.submit(job,t,m):(t,m) for t in tfs for m in methods}
        for f in as_completed(jobs):
            out.append(f.result()); progress(len(out),len(jobs),jobs[f])
    return pd.concat(out,ignore_index=True),frames
