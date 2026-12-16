"""Experimental causal trend dimensions, layered on unchanged V1.24.5."""
import numpy as np
import pandas as pd
import time
from pathlib import Path
from phase1245 import context as baseline
from phase12441_cache import cached_context
from phase121 import TIMEFRAMES,swing_bars
from phase122 import METHODS
from concurrent.futures import ThreadPoolExecutor,as_completed
import hashlib,sys

def baseline_revision():
    # Reconstruct the exact previous package fingerprint, excluding new files.
    root=Path(__file__).parent
    h=hashlib.sha256(b"unified-v1245-revision-1")
    for p in sorted(root.rglob('*.py')):
        if p.name in ('phase125.py','phase125_ui.py','test_phase125.py','phase1251_cache.py','phase1251_ui.py','phase126.py','phase126_ui.py','test_phase126.py'): continue
        h.update(str(p.relative_to(root)).encode())
        h.update((root/'v125_baseline_main.txt').read_bytes() if p==root/'crypto_strategy_backtesting_parallel.py' else p.read_bytes())
    h.update(repr((sys.version,pd.__version__,np.__version__)).encode()); return h.hexdigest()

def trend(x):
    d=x.direction; valid=d.isin(['bullish','bearish']); sign=d.map({'bullish':1,'bearish':-1})
    group=d.ne(d.shift()).cumsum(); age=d.groupby(group).cumcount()+1
    atr=x.atr.replace(0,np.nan); close=x.close
    progress=(close-close.shift(5))*sign/atr
    extreme=close.groupby(group).cummax().where(sign.eq(1),close.groupby(group).cummin())
    depth=(extreme-close)*sign/atr
    efficiency=x.efficiency
    score=(efficiency.clip(0,1)*50+progress.clip(0,3)/3*30+(1-depth.clip(0,3)/3)*20).where(valid & (age>=6))
    strength=np.select([score.ge(70),score.ge(40),score.notna()],['strong','moderate','weak'],default='unknown')
    weakening=score.diff(3).le(-15)&age.gt(6)
    exhaustion=weakening & depth.ge(1) & efficiency.lt(.35)
    stage=np.select([~valid,x.invalidation,age.le(3),x.movement.eq('pullback_recovery'),exhaustion,x.movement.eq('pullback'),x.movement.eq('trend_pause'),weakening,progress.ge(1.5),x.movement.eq('aligned_movement')],['unknown','invalidation','beginning','recovery','exhaustion_candidate','pullback','pause','weakening','impulse','continuation'],default='mixed')
    return pd.DataFrame(dict(direction=d,stage=stage,strength=strength,score=score,age=age,progress_atr=progress,depth_atr=depth,efficiency=efficiency,adaptive_event=x.new_event_adaptive),index=x.index)

def run(data,start,end,progress,prepared_frames=None):
    started=time.perf_counter()
    if prepared_frames is None:
        m=data[['timestamp','open','high','low','close','volume']].sort_values('timestamp'); m=m[(m.timestamp>=start.timestamp()-180*86400)&(m.timestamp<end.timestamp())].copy()
        if m.empty or m.timestamp.iloc[0]>start.timestamp() or m.timestamp.iloc[-1]!=end.timestamp()-60 or not m.timestamp.diff().dropna().eq(60).all(): raise ValueError('Continuous minute data required')
        if not np.isfinite(m.to_numpy()).all() or (m.low<=0).any() or (m.volume<0).any() or (m.high<m[['open','close','low']].max(axis=1)).any() or (m.low>m[['open','close','high']].min(axis=1)).any(): raise ValueError('Invalid OHLCV')
        m.index=pd.to_datetime(m.pop('timestamp'),unit='s',utc=True); frames={t:swing_bars(m,t) for t in TIMEFRAMES}; del m
    else:
        frames=prepared_frames
    revision=baseline_revision()
    def job(t,method):
        tick=time.perf_counter(); b=frames[t]; cut=len(b)//2
        if cut<16: raise ValueError(f'Insufficient candles: {t}')
        x=cached_context(b,method,revision,baseline); y=cached_context(b.iloc[:cut],method,revision,baseline)
        pd.testing.assert_frame_equal(x.iloc[:cut],y,check_dtype=False)
        z=trend(x); pd.testing.assert_frame_equal(z.iloc[:cut],trend(y),check_dtype=False)
        q=z[(z.index>start)&(z.index<=end)].copy(); q['year']=q.index.year
        summary=q.groupby(['year','direction','stage','strength']).size().rename('count').reset_index()
        comparison=pd.DataFrame({'old':x.strength.reindex(q.index),'new':q.strength}).groupby(['old','new']).size().rename('count').reset_index()
        events=[]
        for expiry in (20,40,80,'adaptive'):
            a=x.loc[q.index,'new_event_'+str(expiry)]; events.append(a.value_counts().rename_axis('event').reset_index(name='count').assign(expiry=expiry))
        transitions=q.assign(previous=q.stage.shift()).groupby(['previous','stage']).size().rename('count').reset_index()
        evidence=q.groupby(['stage','strength'],group_keys=False).head(20).reset_index()
        return [v.assign(tf=t,method=method) for v in (summary,comparison,pd.concat(events),transitions,evidence)],dict(tf=t,method=method,seconds=time.perf_counter()-tick)
    out=[]; timings=[]
    with ThreadPoolExecutor(max_workers=5) as pool:
        jobs={pool.submit(job,t,m):(t,m) for t in TIMEFRAMES for m in METHODS}
        for f in as_completed(jobs):
            tables,timing=f.result(); out.append(tables); timings.append(timing); progress(len(out),len(jobs),jobs[f])
    return tuple(pd.concat(v,ignore_index=True) for v in zip(*out))+(pd.DataFrame(timings).assign(total_engine_seconds=time.perf_counter()-started),)
