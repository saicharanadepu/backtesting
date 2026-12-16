"""Experimental unified context, no orders. All inputs are closed candles."""
import numpy as np
import pandas as pd
from phase121 import detect,swing_bars,TIMEFRAMES
from phase122 import classify,METHODS
from phase122_persistent import persistent
from phase123 import events
from phase1243_state import overlay
from phase12441_state import lifecycle, prepare
from phase12441_cache import cached_context, fingerprint
from phase1245_state import decision
from phase1245_unified import unify
import time
from phase123_choch import annotate, prior_context
from phase123_mss import annotate_mss
from concurrent.futures import ThreadPoolExecutor,as_completed

def context(b,s):
    major=classify(b,s,'major'); minor=classify(b,s,'minor'); p=persistent(b,major)
    x=major.set_index('time').rename(columns={'trend':'classical'})
    x['direction']=p.trend.to_numpy(); x['internal']=minor.trend.to_numpy(); x['protected']=p.protected_level.to_numpy()
    x['previous_direction']=x.direction.shift().fillna('insufficient')
    x['previous_protected']=x.protected.shift()
    x['invalidation']=((x.previous_direction=='bullish')&(b.close<x.previous_protected))|((x.previous_direction=='bearish')&(b.close>x.previous_protected))
    tr=pd.concat([b.high-b.low,(b.high-b.close.shift()).abs(),(b.low-b.close.shift()).abs()],axis=1).max(axis=1)
    x['atr']=tr.rolling(14).mean(); x['relative_volume']=b.volume/b.volume.shift().rolling(20).mean().replace(0,np.nan)
    x['efficiency']=b.close.diff(20).abs()/b.close.diff().abs().rolling(20).sum().replace(0,np.nan)
    x['range_high']=b.high.shift().rolling(20).max(); x['range_low']=b.low.shift().rolling(20).min()
    x['range_proxy']=(x.efficiency<.25)&((x.range_high-x.range_low)<=6*x.atr)&b.close.between(x.range_low,x.range_high)
    all_events=[]; prior=prior_context(b,s,major)
    for scale,d in [('major',major),('minor',minor)]:
        e=events(b,s,scale,d); e['scale']=scale; all_events.append(annotate(b,s,e,prior)); e=e[e['mode']=='close']; x[scale+'_break']=e.groupby('time').event.agg(lambda v:'|'.join(sorted(set(v)))).reindex(x.index).fillna('none')
    directional=x.direction.isin(['bullish','bearish']); opposing=directional&x.internal.isin(['bullish','bearish'])&x.internal.ne(x.direction)
    x['condition']=np.select([x.invalidation,x.range_proxy,opposing,directional&x.internal.eq(x.direction),directional],['structural_invalidation','consolidation_candidate','pullback_candidate','aligned_trend','mixed_internal'],default='unresolved')
    x['close']=b.close
    x=overlay(x)
    e=pd.concat(all_events,ignore_index=True)
    # MSS confirmation is emitted at confirmation time, never backdated.
    m=annotate_mss(b,e)
    x['choch_count']=e[e.choch_class=='major_invalidation_candidate'].groupby('time').size().reindex(x.index,fill_value=0)
    x['mss_confirmations']=m[m.mss_bos_time.notna()].groupby('mss_bos_time').size().reindex(x.index,fill_value=0)
    prepared=prepare(s,e)
    for expiry in (20,40,80):
        q=lifecycle(x,b,s,e,expiry,prepared).add_suffix('_'+str(expiry)); x=x.join(q)
    x=x.join(decision(x,e,m).add_suffix("_adaptive"))
    return unify(x,e,m)

def run(data,start,end,progress):
    started=time.perf_counter(); timings=[]
    m=data[['timestamp','open','high','low','close','volume']].sort_values('timestamp'); m=m[(m.timestamp>=start.timestamp()-180*86400)&(m.timestamp<end.timestamp())].copy()
    if m.empty or m.timestamp.iloc[0]>start.timestamp() or m.timestamp.iloc[-1]!=end.timestamp()-60 or not m.timestamp.diff().dropna().eq(60).all(): raise ValueError('Continuous minute data required')
    if not np.isfinite(m.to_numpy()).all() or (m.low<=0).any() or (m.volume<0).any() or (m.high<m[['open','close','low']].max(axis=1)).any() or (m.low>m[['open','close','high']].min(axis=1)).any(): raise ValueError('Invalid OHLCV')
    m.index=pd.to_datetime(m.pop('timestamp'),unit='s',utc=True); frames={t:swing_bars(m,t) for t in TIMEFRAMES}; del m
    revision=fingerprint()
    def job(t,method):
        tick=time.perf_counter(); b=frames[t]; cut=len(b)//2
        if cut<16: raise ValueError(f'Insufficient candles: {t}')
        x=cached_context(b,method,revision,context); y=cached_context(b.iloc[:cut],method,revision,context); pd.testing.assert_frame_equal(x.iloc[:cut],y,check_dtype=False)
        return x,time.perf_counter()-tick
    results={}
    with ThreadPoolExecutor(max_workers=5) as pool:
        jobs={pool.submit(job,t,m):(t,m) for t in TIMEFRAMES for m in METHODS}
        for f in as_completed(jobs):
            results[jobs[f]],elapsed=f.result(); timings.append(dict(tf=jobs[f][0],method=jobs[f][1],seconds=elapsed)); progress(len(results),len(jobs),jobs[f])
    summaries=[]; evidence=[]; alignment=[]; comparisons=[]; transitions=[]; dimensions=[]; ages=[]; prior_comparisons=[]
    for (t,m),x in results.items():
        q=x[(x.index>start)&(x.index<=end)]
        prior_comparisons.append(q.groupby(['v1242_condition','movement']).size().rename('count').reset_index().assign(tf=t,method=m))
        for dim in ['market_direction','movement','structural_validity','lifecycle','event','strength']:
            dimensions.append(q.groupby(dim).size().rename('count').reset_index().rename(columns={dim:'value'}).assign(dimension=dim,tf=t,method=m))
        ages.append(q.groupby('pending_age').size().rename('count').reset_index().assign(tf=t,method=m))
        comparisons.append(q.groupby(['baseline_condition','condition']).size().rename('count').reset_index().assign(tf=t,method=m))
        transitions.append(q.groupby(['event','direction']).size().rename('count').reset_index().assign(tf=t,method=m))
        summaries.append(q.groupby(['direction','internal','condition']).size().rename('count').reset_index().assign(tf=t,method=m))
        evidence.append(q.groupby('condition',group_keys=False).head(20).reset_index().assign(tf=t,method=m))
        for h in (60,240):
            if h<=t: continue
            parent=results[h,m].direction.reindex(q.index,method='ffill'); alignment.append(pd.DataFrame({'local':q.direction,'higher':parent}).groupby(['local','higher'],dropna=False).size().rename('count').reset_index().assign(tf=t,higher_tf=h,method=m))
    extra=[]; details=[]
    for (t,m),x in results.items():
        q=x[(x.index>start)&(x.index<=end)]
        for expiry in (20,40,80,"adaptive"):
            suffix='_'+str(expiry); cols=[c for c in q if c.endswith(suffix)]
            z=q[cols].rename(columns=lambda c:c[:-len(suffix)])
            extra.append(z.groupby(['new_event','new_lifecycle']).size().rename('count').reset_index().assign(tf=t,method=m,expiry=expiry,choch_observations=q.choch_count.sum(),mss_observations=q.mss_confirmations.sum()))
            details.append(z[z.new_event!='none'].reset_index().assign(tf=t,method=m,expiry=expiry))
    return pd.concat(extra),pd.concat(details),pd.concat(summaries),pd.concat(evidence),pd.concat(alignment),pd.concat(comparisons),pd.concat(transitions),pd.concat(dimensions),pd.concat(ages),pd.concat(prior_comparisons),pd.DataFrame(timings).assign(total_engine_seconds=time.perf_counter()-started)
