"""Experimental causal BOS research; no execution."""
import numpy as np
import pandas as pd
from concurrent.futures import ThreadPoolExecutor, as_completed
from phase121 import detect, swing_bars, TIMEFRAMES
from phase122 import classify, METHODS
MODES=('wick','close','displacement')
COLS=['time','side','level','pivot_close','confirmed_at','trend_before','atr','body_atr','mode','event']
def events(b,s,scale,dow_frame=None):
    swings=list(s[s.scale==scale].sort_values(['confirmed_at','pivot_close','side']).itertuples(index=False)); j=0; levels={}; used=set(); rows=[]
    dow=(classify(b,s,scale) if dow_frame is None else dow_frame).trend.shift(1).fillna('insufficient').to_numpy()
    atr=pd.concat([b.high-b.low,(b.high-b.close.shift()).abs(),(b.low-b.close.shift()).abs()],axis=1).max(axis=1).rolling(14).mean().shift(1)
    for i,(t,o,h,l,c,a) in enumerate(zip(b.index,b.open,b.high,b.low,b.close,atr)):
        while j<len(swings) and swings[j].confirmed_at<t:
            e=swings[j]; j+=1
            if e.side not in levels or e.pivot_close>levels[e.side].pivot_close: levels[e.side]=e
        for side,e in levels.items():
            sign=1 if side=='high' else -1; level=e.price; body=sign*(c-o)/a if np.isfinite(a) and a>0 else np.nan
            wick=sign*((h if sign==1 else l)-level)>0; close=sign*(c-level)>0
            for mode,ok in [('wick',wick),('close',close),('displacement',close and body>=1 and sign*(c-level)>=.1*a)]:
                key=(side,e.pivot_close,mode)
                if not ok or key in used: continue
                used.add(key); expected='bullish' if sign==1 else 'bearish'; trend=dow[i]; kind='BOS' if trend==expected else 'opposing_break' if trend in ('bullish','bearish') else 'unclassified_break'
                rows.append((t,side,level,e.pivot_close,e.confirmed_at,trend,a,body,mode,kind))
    return pd.DataFrame(rows,columns=COLS)
def run(data,start,end,tfs,methods,progress,choch=False,mss=False,stage=lambda text:None):
    from queue import Queue, Empty
    from time import monotonic
    updates=Queue()
    stage("Validating minute candles")
    m=data[['timestamp','open','high','low','close','volume']].sort_values('timestamp'); m=m[(m.timestamp>=start.timestamp()-180*86400)&(m.timestamp<end.timestamp())].copy()
    if m.empty or m.timestamp.iloc[0]>start.timestamp() or m.timestamp.iloc[-1]!=end.timestamp()-60 or not m.timestamp.diff().dropna().eq(60).all(): raise ValueError('Continuous minute data required through selected end')
    if not np.isfinite(m.to_numpy()).all() or (m.low<=0).any() or (m.volume<0).any() or (m.high<m[['open','close','low']].max(axis=1)).any() or (m.low>m[['open','close','high']].min(axis=1)).any(): raise ValueError('Invalid candles')
    m.index=pd.to_datetime(m.pop('timestamp'),unit='s',utc=True); frames={}
    for tf in tfs:
        stage(f"Resampling {tf} minutes")
        frames[tf]=swing_bars(m,tf)
    del m
    def job(tf,method):
        b=frames[tf]; cut=len(b)//2
        if cut<16 or not (b.index>start).any(): raise ValueError(f'{tf}: insufficient complete candles')
        updates.put(f"{tf}m {method}: swing detection")
        s=detect(b,method); short=detect(b.iloc[:cut],method); out=[]; counts=[]
        from phase123_choch import prior_context
        major=classify(b,s,"major"); major_short=classify(b.iloc[:cut],short,"major")
        prior=prior_context(b,s,major) if choch else None
        prior_short=prior_context(b.iloc[:cut],short,major_short) if choch else None
        for scale in ('major','minor'):
            updates.put(f"{tf}m {method}: {scale} BOS")
            x=events(b,s,scale,major if scale=="major" else None); y=events(b.iloc[:cut],short,scale,major_short if scale=="major" else None)
            pd.testing.assert_frame_equal(x[x.time.isin(b.index[:cut])].reset_index(drop=True),y,check_dtype=False)
            x['scale']=scale; y['scale']=scale
            if choch:
                from phase123_choch import annotate,outcomes
                updates.put(f"{tf}m {method}: {scale} CHoCH")
                x=annotate(b,s,x,prior); y=annotate(b.iloc[:cut],short,y,prior_short)
                pd.testing.assert_frame_equal(x[x.time.isin(b.index[:cut])].reset_index(drop=True),y,check_dtype=False)
                if mss:
                    from phase123_mss import annotate_mss
                    updates.put(f"{tf}m {method}: {scale} MSS")
                    x=annotate_mss(b[b.index<=end],x)
                    y=annotate_mss(b.iloc[:cut],y)
                    prefix=x[x.time.isin(b.index[:cut])].copy()
                    prefix.loc[prefix.mss_bos_time>b.index[cut-1],'mss_bos_time']=pd.NaT
                    pd.testing.assert_frame_equal(prefix.reset_index(drop=True),y,check_dtype=False)
                    from phase123_mss_adaptive import annotate as adaptive, outcome as adaptive_outcome
                    x=adaptive(b[b.index<=end],x); y=adaptive(b.iloc[:cut],y)
                    prefix=x[x.time.isin(b.index[:cut])].copy()
                    for col in ('mss_bos_time','adaptive_bos_time'):
                        prefix.loc[prefix[col]>b.index[cut-1],col]=pd.NaT
                    pd.testing.assert_frame_equal(prefix.reset_index(drop=True),y,check_dtype=False)
                    x=adaptive_outcome(b[b.index<=end],x)
                x=outcomes(b[b.index<=end],x)
            x=x[x.time.isin(b.index[(b.index>start)&(b.index<=end)])].copy(); x['tf']=tf; x['method']=method; out.append(x)
            for mode in MODES:
                q=x[x['mode']==mode]; counts.append(dict(tf=tf,method=method,scale=scale,mode=mode,events=len(q),bos=int((q.event=='BOS').sum()),opposing=int((q.event=='opposing_break').sum()),unclassified=int((q.event=='unclassified_break').sum()),prefix='passed'))
        return pd.concat(out,ignore_index=True),pd.DataFrame(counts)
    out=[]; counts=[]
    with ThreadPoolExecutor(max_workers=5) as pool:
        jobs={pool.submit(job,t,m):(t,m) for t in tfs for m in methods}
        pending=set(jobs)
        from concurrent.futures import wait, FIRST_COMPLETED
        started=monotonic(); latest="Starting workers"
        while pending:
            done,pending=wait(pending,timeout=1,return_when=FIRST_COMPLETED)
            while not updates.empty(): latest=updates.get_nowait()
            stage(f"{latest} | {len(out)}/{len(jobs)} jobs | {monotonic()-started:.0f}s elapsed")
            for f in done:
                x,c=f.result(); out.append(x); counts.append(c); progress(len(out),len(jobs),jobs[f])
    return pd.concat(out,ignore_index=True),pd.concat(counts,ignore_index=True)
