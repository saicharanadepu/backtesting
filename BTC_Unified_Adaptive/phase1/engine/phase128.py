"""Point-in-time BTC research. All timestamps UTC. No execution."""
import pandas as pd
import numpy as np
from phase121 import detect,swing_bars,TIMEFRAMES
from phase122 import classify,METHODS
from phase122_lifecycle import lifecycle
from phase123 import events
from phase123_choch import prior_context,annotate
from phase123_mss import annotate_mss

def minutes(data,end):
    cols=['open','high','low','close','volume']
    m=data.loc[data.timestamp<end.timestamp(),['timestamp']+cols].sort_values('timestamp')
    if m.empty: raise ValueError('No closed minutes before cutoff')
    m.index=pd.to_datetime(m.pop('timestamp'),unit='s',utc=True)
    if not m.index.equals(m.index.floor('min')) or not m.index.to_series().diff().dropna().eq(pd.Timedelta(minutes=1)).all():
        raise ValueError('Missing, duplicate or misaligned minutes in history. Repair source before replay.')
    if not np.isfinite(m.to_numpy()).all() or (m.low<=0).any() or (m.volume<0).any() or (m.high<m[['low','open','close']].max(axis=1)).any() or (m.low>m[['high','open','close']].min(axis=1)).any():
        raise ValueError('Invalid OHLCV')
    return m

def structure(b,method,swings=None):
    s=detect(b,method) if swings is None else swings
    major=classify(b,s,'major')
    q=lifecycle(b,major,s,"major").set_index('time').rename(columns={'trend':'trend','classical_trend':'dow'})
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
        ev=events(b,s,scale,d)
        ev=ev.loc[ev['mode']=='close'].copy()
        ev['scale']=scale
        q[scale+'_smc']='none'
        q[scale+'_level']=np.nan
        q[scale+'_mss']='none'
        if ev.empty: continue
        ev=annotate(b,s,ev,prior)
        if not (ev.confirmed_at<ev.time).all(): raise AssertionError('Unconfirmed swing')
        side=ev.side.map({'high':'up','low':'down'})
        kind=ev.event.mask(ev.choch_class.eq('major_invalidation_candidate'),'CHoCH_candidate')
        ev['signal']=kind+'_'+side
        for t,g in ev.groupby('time'):
            q.at[t,scale+'_smc']='|'.join(sorted(set(g.signal)))
            if len(g)==1: q.at[t,scale+'_level']=g.level.iloc[0]
        # Keep scale-specific confirmations at their arrival time.
        ms=annotate_mss(b,ev)
        for t,g in ms.dropna(subset=['mss_bos_time']).groupby('mss_bos_time'):
            q.at[t,scale+'_mss']='|'.join(sorted(set(g.side.map({'high':'up','low':'down'}))))
    q['context']=np.select([q.trend.eq('insufficient'),q.reason.isin(['protected_break']),
        q.trend.isin(['sideways','transitional']),q.warning,
        q.minor_trend.isin(['bullish','bearish']) & q.minor_trend.ne(q.trend),q.trend.eq(q.minor_trend)],
        ['insufficient','invalidation','uncertain','weakening_candidate','pullback_candidate','aligned'],default='mixed')
    return q

def replay(m,tf,method,start,end):
    b=swing_bars(m,tf)
    if b.empty: return None,[],None
    full=structure(b,method)
    view=full.loc[(full.index>start)&(full.index<=end)]
    checks=[]
    for t in view.index[[int(len(view)*f) for f in (.25,.5,.75)]].unique() if len(view) else []:
        if t==b.index[-1]: continue
        # Rebuild from raw minutes, including the entire earlier history.
        prefix=swing_bars(m.loc[m.index<t],tf)
        pd.testing.assert_frame_equal(b.loc[:t],prefix,check_exact=True,check_freq=False)
        pd.testing.assert_frame_equal(full.loc[:t],structure(prefix,method),check_dtype=False,check_exact=True,check_freq=False)
        checks.append(dict(tf=tf,method=method,cutoff=t,passed=True))
    return view,checks,full.tail(1)

FIELDS=['trend','dow','high_label','low_label','major_smc','minor_smc','major_mss','minor_mss']
def score(q,labels,tf,method):
    labels=labels.loc[labels.tf==tf].copy()
    labels.index=pd.to_datetime(labels.timestamp,utc=True)
    if labels.index.has_duplicates: raise ValueError('Duplicate chart labels')
    rows=[]
    for field in FIELDS:
        if field not in labels: continue
        actual=labels[field].dropna().astype(str)
        pred=q[field].reindex(actual.index).fillna('unavailable').astype(str)
        for cls in sorted(set(actual)|set(pred)):
            tp=int(((actual==cls)&(pred==cls)).sum())
            n=int((pred==cls).sum()); support=int((actual==cls).sum())
            rows.append(dict(tf=tf,method=method,field=field,label=cls,support=support,predicted=n,correct=tp,
                precision=tp/n if n else None,recall=tp/support if support else None))
    return rows
