"""DB001 standalone double bottom candidate recognition from confirmed frozen swings.
Formation is developing until a separate neckline breakout. Research only.
"""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
from flag_pole_anchor_audit import events
def detect(b,e,ctx):
    prev=b.close.shift();atr=pd.concat([b.high-b.low,(b.high-prev).abs(),(b.low-prev).abs()],axis=1).max(axis=1).ewm(span=14,min_periods=14,adjust=False).mean().shift()
    rows=[]
    for scale,g in e[e.scale.isin(['micro','minor'])].groupby('scale'):
        last=[];used=set()
        for v in g.sort_values('confirmed').itertuples():
            last.append(v)
            if len(last)>4:last.pop(0) # four structural anchors, not fixed candle length
            if len(last)<4:continue
            a,l1,h,l2=last
            if [a.side,l1.side,h.side,l2.side]!=[1,-1,1,-1]:continue
            if not a.origin<l1.origin<h.origin<l2.origin:continue
            t=l2.confirmed
            unit=atr.asof(t)
            if not np.isfinite(unit) or unit<=0:continue
            depth=h.price-max(l1.price,l2.price);decline=a.price-l1.price
            if depth<=0 or decline<=0:continue
            # Partial bearish decline with a meaningful rebound and similar lows relative to rebound.
            if decline<2*unit or depth<1.5*unit or abs(l1.price-l2.price)>min(unit,.35*depth):continue
            # Prior directional context observed before first bottom, not hindsight.
            prior=ctx.trend.asof(l1.origin-pd.Timedelta(nanoseconds=1))
            if prior!='bearish':continue
            # Don't call an already-broken neckline a developing formation.
            path=b.loc[l2.origin:t]
            if (path.close>h.price).any() or (path.close<min(l1.price,l2.price)-.25*unit).any():continue
            key=(l1.origin,l2.origin)
            if key in used:continue
            used.add(key)
            rows.append(dict(scale=scale,detected_at=t,prior_high=a.origin,first_bottom=l1.origin,neckline_origin=h.origin,second_bottom=l2.origin,neckline=h.price,lower=min(l1.price,l2.price),depth_atr=depth/unit,decline_atr=decline/unit,gap_atr=abs(l1.price-l2.price)/unit,prior_trend=prior))
    d=pd.DataFrame(rows,columns=['scale','detected_at','prior_high','first_bottom','neckline_origin','second_bottom','neckline','lower','depth_atr','decline_atr','gap_atr','prior_trend'])
    return d.sort_values('detected_at',kind='stable').drop_duplicates(['first_bottom','second_bottom']).reset_index(drop=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('candles');p.add_argument('origins');p.add_argument('context');p.add_argument('output');a=p.parse_args()
    b=pd.read_csv(a.candles,parse_dates=['utc_close']).set_index('utc_close')
    cols=[f'{scale}_{side}_origin' for scale in ('micro','minor','major') for side in ('high','low')]
    s=pd.read_csv(a.origins,parse_dates=['timestamp']+cols).set_index('timestamp')
    ctx=pd.read_csv(a.context,usecols=['timestamp','trend'],parse_dates=['timestamp']).set_index('timestamp')
    e=events(s);d=detect(b,e,ctx);d.to_csv(a.output,index=False);print(d.scale.value_counts())
    cut=pd.Timestamp('2021-06-30',tz='UTC');z=detect(b.loc[:cut],e[e.confirmed<=cut],ctx.loc[:cut]);pd.testing.assert_frame_equal(z.reset_index(drop=True),d[d.detected_at<=cut].reset_index(drop=True));print('prefix passed',len(z))
