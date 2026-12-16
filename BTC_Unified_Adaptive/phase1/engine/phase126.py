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

def ranges(b,x,window=20,eff_limit=.25):
    atr=x.atr.replace(0,np.nan); hi=b.high.shift().rolling(window).max(); lo=b.low.shift().rolling(window).min()
    width=(hi-lo)/atr; efficiency=b.close.diff(window).abs()/b.close.diff().abs().rolling(window).sum().replace(0,np.nan)
    compression=(b.high-b.low).rolling(5).mean()/((b.high-b.low).shift(5).rolling(window).mean().replace(0,np.nan))
    candidate=efficiency.le(eff_limit)&width.le(8)&b.close.between(lo,hi)
    direction=x.direction.isin(['bullish','bearish'])
    # Freeze boundaries at confirmation, retain until a close outside; reclaim within five bars.
    state=[]; event=[]; upper=[]; lower=[]; ages=[]; active=False; h=l=np.nan; age=0; streak=0; pending=0; side=0
    for c,u,v,ok,trend in zip(b.close.to_numpy(),hi.to_numpy(),lo.to_numpy(),candidate.to_numpy(),direction.to_numpy()):
        e='none'; streak=streak+1 if ok else 0
        if active:
            age+=1
            if c>h or c<l:
                side=1 if c>h else -1; e='break_up' if side==1 else 'break_down'; active=False; pending=5
        elif pending:
            if l<=c<=h:
                e='failed_break_reclaim'; active=True; pending=0; age+=1
            else:
                pending-=1
                if not pending: e='outside_persisted'
        elif streak>=3 and np.isfinite(u) and np.isfinite(v):
            active=True; h=u; l=v; age=1; e='range_start'
        state.append(('trend_pause' if trend else 'independent_range_candidate') if active else ('break_pending' if pending else 'outside_range'))
        event.append(e); upper.append(h if active or pending or e!='none' else np.nan); lower.append(l if active or pending or e!='none' else np.nan); ages.append(age if active else 0)
    return pd.DataFrame(dict(direction=x.direction,state=state,event=event,upper=upper,lower=lower,age=ages,width_atr=width,efficiency=efficiency,compression_ratio=compression,volatility=np.select([compression.lt(.7),compression.gt(1.3)],['compression','expansion'],default='neutral'),close=b.close),index=b.index)

def run(frames,start,end,progress):
    tick=time.perf_counter(); revision=baseline_revision(); configs=[(20,.25),(40,.25),(20,.35)]
    def job(t,m):
        ts=time.perf_counter(); b=frames[t]; cut=len(b)//2; x=cached_context(b,m,revision,context); y=cached_context(b.iloc[:cut],m,revision,context); pd.testing.assert_frame_equal(x.iloc[:cut],y,check_dtype=False)
        out=[]
        for w,e in configs:
            z=ranges(b,x,w,e); pd.testing.assert_frame_equal(z.iloc[:cut],ranges(b.iloc[:cut],y,w,e),check_dtype=False); q=z[(z.index>start)&(z.index<=end)].copy(); q['year']=q.index.year
            summary=q.groupby(['year','direction','state','volatility']).size().reset_index(name='count'); events=q[q.event!='none'].reset_index(); comparison=pd.DataFrame({'old':x.movement.reindex(q.index),'new':q.state}).groupby(['old','new']).size().reset_index(name='count'); evidence=q.groupby(['state','volatility'],group_keys=False).head(20).reset_index(); out.append([a.assign(tf=t,method=m,window=w,eff_limit=e) for a in (summary,events,comparison,evidence)])
        return [pd.concat(a,ignore_index=True) for a in zip(*out)],dict(tf=t,method=m,seconds=time.perf_counter()-ts)
    out=[]; timings=[]
    with ThreadPoolExecutor(max_workers=5) as pool:
        jobs={pool.submit(job,t,m):(t,m) for t in TIMEFRAMES for m in METHODS}
        for f in as_completed(jobs):
            a,b=f.result(); out.append(a); timings.append(b); progress(len(out),len(jobs),jobs[f])
    return tuple(pd.concat(a,ignore_index=True) for a in zip(*out))+(pd.DataFrame(timings).assign(total_engine_seconds=time.perf_counter()-tick),)
