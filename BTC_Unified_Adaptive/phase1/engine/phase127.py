"""Causal experimental range recognition; no trade signals."""
import numpy as np
import pandas as pd
import time
from concurrent.futures import ThreadPoolExecutor,as_completed
from phase125 import baseline_revision
from phase1245 import context
from phase12441_cache import cached_context
from phase122 import METHODS
from phase121 import TIMEFRAMES

from phase126 import ranges as original
RECLAIM=5
CAP=80

def ranges(b,x,window=20,eff_limit=.25,cap=CAP):
    if not b.index.equals(x.index) or not b.index.is_unique or not b.index.is_monotonic_increasing:
        raise ValueError("Expected aligned, chronological, unique bars")
    if not np.isfinite(b[['high','low','close']].to_numpy()).all():
        raise ValueError("Invalid price data")
    atr=x.atr.replace(0,np.nan); hi=b.high.shift().rolling(window).max(); lo=b.low.shift().rolling(window).min()
    width=(hi-lo)/atr; efficiency=b.close.diff(window).abs()/b.close.diff().abs().rolling(window).sum().replace(0,np.nan)
    compression=(b.high-b.low).rolling(5).mean()/((b.high-b.low).shift(5).rolling(window).mean().replace(0,np.nan))
    candidate=efficiency.le(eff_limit)&width.le(8)&b.close.between(lo,hi)
    direction=x.direction.isin(['bullish','bearish'])
    # Freeze boundaries at confirmation, retain until a close outside; reclaim within five bars.
    state=[]; event=[]; upper=[]; lower=[]; ages=[]; waits=[]; identifiers=[]
    active=False; h=l=np.nan; age=streak=pending=rid=0
    for c,u,v,ok,trend in zip(b.close,hi,lo,candidate,direction):
        e='none'; wait=0
        if active or pending:
            age+=1
        if pending:
            wait=RECLAIM-pending+1
            if l<=c<=h:
                e='failed_break_reclaim'; active=True; pending=0
            else:
                pending-=1
                if not pending: e='outside_persisted'
        elif active:
            if age>cap:
                active=False; e='range_expired'
            elif c>h or c<l:
                e='break_up' if c>h else 'break_down'; active=False; pending=RECLAIM
        else:
            streak=streak+1 if ok else 0
            if streak>=3 and np.isfinite(u) and np.isfinite(v):
                active=True; h=u; l=v; age=1; rid+=1; e='range_start'; streak=0
        # A break on the last eligible bar keeps its full resolution window.
        if e=='failed_break_reclaim' and age>cap:
            active=False
        waits.append(wait); identifiers.append(rid if active or pending or e!='none' else 0)
        state.append(('trend_pause' if trend else 'independent_range_candidate') if active else ('break_pending' if pending else 'outside_range'))
        event.append(e); upper.append(h if active or pending or e!='none' else np.nan); lower.append(l if active or pending or e!='none' else np.nan); ages.append(age if identifiers[-1] else 0)
    return pd.DataFrame(dict(direction=x.direction,state=state,event=event,upper=upper,lower=lower,age=ages,range_id=identifiers,bars_after_break=waits,width_atr=width,efficiency=efficiency,compression_ratio=compression,volatility=np.select([compression.lt(.7),compression.gt(1.3)],['compression','expansion'],default='neutral'),close=b.close),index=b.index)

def run(frames,start,end,progress,record=None):
    tick=time.perf_counter(); revision=baseline_revision(); configs=[(20,.25),(40,.25),(20,.35)]
    def job(t,m):
        ts=time.perf_counter(); b=frames[t]
        if not b.index.to_series().diff().dropna().eq(pd.Timedelta(minutes=t)).all():
            raise ValueError(f"{t}m missing or irregular candles")
        idx=np.flatnonzero((b.index>start)&(b.index<=end))
        if len(idx)<4: raise ValueError(f"{t}m needs at least four evaluation candles")
        x=cached_context(b,m,revision,context)
        prefixes={}
        for fraction in (.25,.5,.75):
            cut=int(idx[int(len(idx)*fraction)])
            y=cached_context(b.iloc[:cut],m,revision,context)
            pd.testing.assert_frame_equal(x.iloc[:cut],y,check_dtype=False,check_exact=True)
            prefixes[cut]=y
        out=[]
        for w,e in configs:
            z=ranges(b,x,w,e)
            for cut,y in prefixes.items():
                pd.testing.assert_frame_equal(z.iloc[:cut],ranges(b.iloc[:cut],y,w,e),check_dtype=False,check_exact=True)
            q=z.iloc[idx].copy(); q['year']=q.index.year
            if record is not None: record(t,m,w,e,b,x,q)
            old=original(b,x,w,e).iloc[idx]
            delta=pd.DataFrame({'v126':old.event,'v127':q.event}).groupby(['v126','v127']).size().reset_index(name='bars')
            checks=pd.DataFrame([dict(cutoff=b.index[c-1],bars=c,exact_match=True) for c in prefixes])
            summary=q.groupby(['year','direction','state','volatility']).size().reset_index(name='count'); events=q[q.event!='none'].reset_index(); comparison=pd.DataFrame({'old':x.movement.reindex(q.index),'new':q.state}).groupby(['old','new']).size().reset_index(name='count'); evidence=q.groupby(['state','volatility'],group_keys=False).head(20).reset_index(); out.append([a.assign(tf=t,method=m,window=w,eff_limit=e) for a in (summary,events,comparison,evidence,delta,checks)])
        return [pd.concat(a,ignore_index=True) for a in zip(*out)],dict(tf=t,method=m,seconds=time.perf_counter()-ts)
    out=[]; timings=[]
    with ThreadPoolExecutor(max_workers=5) as pool:
        jobs={pool.submit(job,t,m):(t,m) for t in TIMEFRAMES for m in METHODS}
        for f in as_completed(jobs):
            a,b=f.result(); out.append(a); timings.append(b); progress(len(out),len(jobs),jobs[f])
    return tuple(pd.concat(a,ignore_index=True) for a in zip(*out))+(pd.DataFrame(timings).assign(total_engine_seconds=time.perf_counter()-tick),)
