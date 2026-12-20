"""Independent experimental flag recognition from frozen confirmed swing events."""
import argparse
from itertools import groupby
from pathlib import Path
import numpy as np
import pandas as pd
from flag_pole_anchor_audit import events

def detect(b,e):
    # Causal prior ATR; no fixed formation duration.
    prev=b.close.shift();atr=pd.concat([b.high-b.low,(b.high-prev).abs(),(b.low-prev).abs()],axis=1).max(axis=1).ewm(span=14,min_periods=14,adjust=False).mean().shift()
    previous_minor=None;active=None;micro=[];out=[]
    for t,group in groupby(e[e.scale.isin(['minor','micro'])].itertuples(index=False),key=lambda v:v.confirmed):
        g=list(group)
        if t not in b.index or not np.isfinite(atr.at[t]) or atr.at[t]<=0:continue
        unit=atr.at[t]
        for v in (v for v in g if v.scale=='minor'):
            if previous_minor is not None and v.side==-previous_minor.side and v.origin>previous_minor.origin and v.side*(v.price-previous_minor.price)>=2*unit:
                active=(previous_minor,v,t)
            previous_minor=v
        micro.extend(v for v in g if v.scale=='micro')
        if active is not None:micro=[v for v in micro if v.origin>=active[1].origin]
        elif previous_minor is not None:micro=[v for v in micro if v.origin>=previous_minor.origin]
        if active is None:continue
        base,pole,known=active;side=pole.side;span=side*(pole.price-base.price)
        path=b.iloc[b.index.searchsorted(pole.origin,side='right'):b.index.searchsorted(t,side='right')]
        if path.empty:continue
        pull=side*(pole.price-(path.low.min() if side==1 else path.high.max()))
        # Retire completed/invalidated poles; tiny wick beyond pole not sufficient to retire.
        if pull>=.8*span or (side*(path.close-pole.price)>0).any():
            active=None;continue
        if pull<=0:continue
        q=[v for v in micro if pole.origin<=v.origin<=t]
        h=[v for v in q if v.side==1];l=[v for v in q if v.side==-1]
        if min(len(h),len(l))<2:continue
        h=h[-2:];l=l[-2:]
        # Require distinct anchored reactions and chronological overlap.
        if not (h[0].origin<h[1].origin and l[0].origin<l[1].origin and max(h[0].origin,l[0].origin)<min(h[1].origin,l[1].origin)):continue
        def line(a):
            u,v=a;dt=(v.origin-u.origin).total_seconds()
            slope=(v.price-u.price)/dt
            return slope,v.price+slope*(t-v.origin).total_seconds()
        hs,upper=line(h);ls,lower=line(l)
        duration=(max(h[-1].origin,l[-1].origin)-min(h[0].origin,l[0].origin)).total_seconds()
        # Countertrend or flat, with volatility-normalized parallelism; experimental thresholds.
        if max(side*hs,side*ls)*duration>.25*unit or abs(hs-ls)*duration>unit:continue
        if upper<=lower or upper-lower<.5*unit:continue
        # Reject crossings of fitted channel before signal using completed candles within fitted interval.
        start=max(h[0].origin,l[0].origin)
        qbar=b.loc[start:t]
        dt=(qbar.index-t).total_seconds()
        if ((qbar.close>upper+hs*dt+.5*unit)|(qbar.close<lower+ls*dt-.5*unit)).any():continue
        out.append(dict(pattern='Bull Flag Continuation' if side==1 else 'Bear Flag Continuation',side=side,detected_at=t,pole_start=base.origin,pole_end=pole.origin,pole_confirmed=known,pullback_start=start,upper=upper,lower=lower,retracement=pull/span,pole_atr=span/unit,high_origins='|'.join(str(v.origin) for v in h),low_origins='|'.join(str(v.origin) for v in l)))
        active=None # one detection per pole
    return pd.DataFrame(out,columns=['pattern','side','detected_at','pole_start','pole_end','pole_confirmed','pullback_start','upper','lower','retracement','pole_atr','high_origins','low_origins'])
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('candles');p.add_argument('origins');p.add_argument('output',type=Path);a=p.parse_args()
    b=pd.read_csv(a.candles,parse_dates=['utc_close']).set_index('utc_close')
    cols=[f'{scale}_{side}_origin' for scale in ('micro','minor','major') for side in ('high','low')]
    s=pd.read_csv(a.origins,parse_dates=['timestamp']+cols).set_index('timestamp');e=events(s)
    d=detect(b,e);d.to_csv(a.output,index=False);print(d.pattern.value_counts().to_string())
    cut=pd.Timestamp('2021-06-30',tz='UTC');z=detect(b.loc[:cut],e[e.confirmed<=cut]);pd.testing.assert_frame_equal(z.reset_index(drop=True),d[d.detected_at<=cut].reset_index(drop=True));print('prefix passed',len(z))
