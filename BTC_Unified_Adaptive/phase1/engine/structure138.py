"""Experimental event-driven Dow lifecycle; only closed candles and confirmed pivots."""
import pandas as pd
import numpy as np

def lifecycle(b, classical, swings, scale, atr):
    events=list(swings[swings.scale==scale].sort_values(['confirmed_at','pivot_close','side']).itertuples(index=False))
    j=0; levels={}; state='insufficient'; protected=np.nan; since=None; broken_at=None; anchor=None; origin=None; rows=[]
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
from phase123 import COLS as EVENT_COLS
from phase123_choch import annotate
from phase122 import classify
from momentum138 import shift_events
def events(b,s,scale,dow_frame,atr):
    swings=list(s[s.scale==scale].sort_values(['confirmed_at','pivot_close','side']).itertuples(index=False)); j=0; levels={}; used=set(); rows=[]
    dow=(classify(b,s,scale) if dow_frame is None else dow_frame).trend.shift(1).fillna('insufficient').to_numpy()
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
    return pd.DataFrame(rows,columns=EVENT_COLS)
def structural_context(q):
    """Causal priority for one authoritative market context per completed candle.

    Minor opposing structure while the protected level remains intact is a
    pullback, not automatically higher-timeframe trend exhaustion. Dow
    disagreement without such a minor pullback remains a weakening candidate.
    No events are backdated and the authoritative trend is never overwritten.
    """
    direction = q.trend.isin(['bullish', 'bearish'])
    intact = direction & q.protected_level.notna() & (
        ((q.trend == 'bullish') & q.close.ge(q.protected_level)) |
        ((q.trend == 'bearish') & q.close.le(q.protected_level))
    )
    opposing_minor = intact & q.minor_trend.isin(['bullish','bearish']) & q.minor_trend.ne(q.trend)
    return np.select([
        q.trend.eq('insufficient'),
        q.reason.eq('protected_break'),
        q.trend.isin(['sideways','transitional']),
        opposing_minor,
        q.warning,
        direction & q.trend.eq(q.minor_trend)
    ], [
        'insufficient','invalidation','uncertain',
        'pullback_candidate','weakening_candidate','aligned'
    ], default='mixed')


def structure(b,s,f):

    major=classify(b,s,'major')
    q=lifecycle(b,major,s,"major",f.atr).set_index('time').rename(columns={'trend':'trend','classical_trend':'dow'})
    q.index.name='timestamp'
    q["trend_origin"]=pd.to_datetime(q.trend_origin,utc=True).where(q.trend.isin(["bullish","bearish"]))
    prior=q[["trend","protected_level"]].shift(1)
    q['close']=b.close
    q['previous_protected']=q.protected_level.shift()
    for scale in ('major','minor'):
        d=major if scale=='major' else classify(b,s,scale)
        if scale=='minor':
            for col in ['trend','high_label','low_label']:
                q['minor_'+col]=d[col].to_numpy()
        # Unified Phase 1 decision contract: major BOS/opposing breaks must be
        # assessed against the *previous authoritative protected trend*, not
        # the classical Dow label. Dow can legitimately disagree for many bars.
        # Minor events retain their own minor-scale Dow frame.
        event_trend = (q[['trend']].reset_index().rename(columns={'timestamp': 'time'})
                       if scale == 'major' else d)
        ev=events(b,s,scale,event_trend,f.atr)
        ev=ev.loc[ev['mode']=='close'].copy()
        ev['scale']=scale
        q[scale+'_smc']='none'
        q[scale+'_level']=np.nan
        q[scale+'_mss']='none'
        if ev.empty:
            ev['choch_class']=''
            ev['signal']=''
        else:
            ev=annotate(b,s,ev,prior)
        q=q.drop(columns=[scale+'_mss']).join(shift_events(b,ev,f).add_prefix(scale+'_'))
        if ev.empty: continue
        if not (ev.confirmed_at<ev.time).all(): raise AssertionError('Unconfirmed swing')
        side=ev.side.map({'high':'up','low':'down'})
        kind=ev.event.mask(ev.choch_class.eq('major_invalidation_candidate'),'CHoCH_candidate')
        ev['signal']=kind+'_'+side
        for t,g in ev.groupby('time'):
            q.at[t,scale+'_smc']='|'.join(sorted(set(g.signal)))
            if len(g)==1: q.at[t,scale+'_level']=g.level.iloc[0]
    q['context']=structural_context(q)
    return q

