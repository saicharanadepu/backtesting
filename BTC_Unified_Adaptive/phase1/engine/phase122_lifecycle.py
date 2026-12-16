"""Experimental event-driven Dow lifecycle; only closed candles and confirmed pivots."""
import pandas as pd
import numpy as np

def lifecycle(b, classical, swings, scale):
    events=list(swings[swings.scale==scale].sort_values(['confirmed_at','pivot_close','side']).itertuples(index=False))
    j=0; levels={}; state='insufficient'; protected=np.nan; since=None; broken_at=None; anchor=None; origin=None; rows=[]
    atr=pd.concat([b.high-b.low,(b.high-b.close.shift()).abs(),(b.low-b.close.shift()).abs()],axis=1).max(axis=1).rolling(14,min_periods=1).mean()
    for r,c,a in zip(classical.itertuples(index=False),b.close,atr):
        old=state; fresh=False; reason='hold'; warning=False
        while j<len(events) and events[j].confirmed_at<=r.time:
            e=events[j]; j+=1
            if e.side not in levels or e.pivot_close>levels[e.side].pivot_close: levels[e.side]=e; fresh=True
        hi=levels.get('high'); lo=levels.get('low')
        if state in ('bullish','bearish'):
            bull=state=='bullish'; warning=r.trend!=state
            if (bull and c<protected) or (not bull and c>protected):
                state='transitional'; broken_at=r.time; reason='protected_break'; warning=True
            elif hi is not None and lo is not None:
                # Ratchet only after a close breaks the prior continuation anchor.
                if bull and c>anchor and lo.price>protected and lo.pivot_close<r.time:
                    protected=lo.price; anchor=max(c,hi.price); reason='continuation_break'
                elif not bull and c<anchor and hi.price<protected and hi.pivot_close<r.time:
                    protected=hi.price; anchor=min(c,lo.price); reason='continuation_break'
                else: reason='internal_pullback' if warning else 'hold_trend'
        elif hi is not None and lo is not None:
            # Require fresh post-invalidation evidence, never re-enter on stale labels.
            eligible=fresh and (broken_at is None or (hi.confirmed_at>broken_at and lo.confirmed_at>broken_at))
            if eligible and r.trend=='bullish' and c>=lo.price:
                state='bullish'; protected=lo.price; anchor=max(c,hi.price); origin=lo.pivot_close; reason='new_bullish_structure'
            elif eligible and r.trend=='bearish' and c<=hi.price:
                state='bearish'; protected=hi.price; anchor=min(c,lo.price); origin=hi.pivot_close; reason='new_bearish_structure'
            elif r.trend!='insufficient':
                # Range proxy, not independent ground truth.
                state='sideways' if hi.price>=c>=lo.price and hi.price-lo.price<=4*a else 'transitional'; reason='range_proxy' if state=='sideways' else 'await_fresh_structure'
        if state!=old or since is None: since=r.time
        rows.append((state,protected if state in ('bullish','bearish') else np.nan,warning,reason,since,origin))
    x=classical.copy(); x['classical_trend']=x.trend
    x[['trend','protected_level','warning','reason','state_since','trend_origin']]=pd.DataFrame(rows,index=x.index)
    return x
