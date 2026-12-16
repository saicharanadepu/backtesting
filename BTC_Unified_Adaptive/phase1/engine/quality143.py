"""Rank existing E142 alerts without selecting on future outcomes."""
import numpy as np
import pandas as pd
from challenger142 import context as original_context, report as original_report
METHOD='Q143_quality'
FACTORS=['swing_evidence','persistence','participation','displacement','range_evidence','recovery_evidence']
def unit(x):
    x=x.clip(lower=0)
    return x/(1+x)

def rank_alerts(q):
    x=q.copy(deep=False)
    d=x.watch_event.map({'up':1.,'down':-1.})
    idx=d.dropna().index
    u=x.atr.where(x.atr>0)
    hi=x.micro_high_price.ffill().shift()
    lo=x.micro_low_price.ffill().shift()
    ref=hi.where(d>0,lo)
    factors=pd.DataFrame(index=x.index)
    factors['swing_evidence']=unit((hi-lo).abs()/(u*x.minor_threshold))
    factors['persistence']=((1+d*x.signed_efficiency.shift())/2).clip(0,1)
    factors['participation']=unit(x.relative_volume)
    body=(d*(x.close-x.open)/(x.high-x.low).replace(0,np.nan)).clip(0,1)
    factors['displacement']=(unit(d*(x.close-ref)/(u*x.break_units.replace(0,np.nan)))+body)/2
    # Count completed moves between halves of the active range, excluding trigger candle.
    mid=(x.upper+x.lower)/2
    half=np.sign(x.close-mid)
    crossed=(half*half.shift()<0)&x.range_id.eq(x.range_id.shift())&x.range_id.gt(0)
    rotations=crossed.groupby(x.range_id).cumsum()-crossed.astype(int)
    boundary=x.upper.where(d>0,x.lower)
    outside=d*(x.close-boundary)>0
    factors['range_evidence']=((unit(rotations)+outside.astype(float))/2).where(mid.notna())
    recovery=x.recovery_pct.clip(0,100)/100
    factors['recovery_evidence']=recovery.where(x.watch_kind.eq('recovery'))
    f=factors.loc[idx].fillna(.5)
    score=f.mean(axis=1)*100
    lower=score.expanding().quantile(1/3).shift()
    upper=score.expanding().quantile(2/3).shift()
    tier=np.select([lower.isna() | lower.eq(upper),score>=upper,score<=lower],['unranked','upper','lower'],default='middle')
    f['quality_score']=score
    f['tier']=tier
    f['lower_cut']=lower
    f['upper_cut']=upper
    f['range_rotations']=rotations.loc[idx].where(mid.loc[idx].notna())
    from replay_memory import extend
    return extend(x,f)

def context(q):
    x=original_context(q)
    if 'tier' not in x:return x
    h=x.get('higher_trend',pd.Series(index=x.index,dtype=object))
    for value in ['transitional','sideways','insufficient']:
        x.loc[x.watch_side.ne(0)&h.eq(value),'watch_context']=value
    return x

def report(q,tf,folds):
    e=original_report(q,tf,folds)
    if e.empty or 'tier' not in q:return e
    e.loc[e.source=='E142','source']='Q143'
    return e.join(q[FACTORS+['quality_score','tier','lower_cut','upper_cut','range_rotations']],on='timestamp')

def breakdown(e,extra=None):
    rows=[]
    keys=['tf']+(extra or [])+['tier']
    for key,g in e[e.source.eq('Q143')].groupby(keys,sort=False):
        v=g[g.outcome!='incomplete']
        rows.append(dict(**dict(zip(keys,key)),alerts=len(g),evaluated=len(v),favorable=int(v.outcome.eq('favorable').sum()),
             adverse=int(v.outcome.eq('adverse').sum()),unresolved=int(v.outcome.eq('unresolved').sum()),
             favorable_pct=round(100*v.outcome.eq('favorable').mean(),2)))
    return pd.DataFrame(rows)
