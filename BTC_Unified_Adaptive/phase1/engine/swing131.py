"""Causal swing diagnostics and experimental adaptive displacement detector."""
import numpy as np
import pandas as pd
from phase121 import COLS
ADAPT='A131_adaptive'

def inspect(b,adaptive=True):
    prior=b.close.shift()
    atr=pd.concat([b.high-b.low,(b.high-prior).abs(),(b.low-prior).abs()],axis=1).max(axis=1).rolling(14).mean()
    norm=atr.shift().rolling(64,min_periods=14).median().div(atr.replace(0,np.nan)).fillna(1.)
    audit=pd.DataFrame(index=b.index)
    parts=[]
    for scale,w,base in [('major',5,2.5),('minor',2,1.),('micro',1,.5)]:
        threshold=(norm*1.75).clip(1.25,2.5) if adaptive and scale=='major' else pd.Series(base,index=b.index)
        for side,sgn,v in [('high',1,b.high),('low',-1,b.low)]:
            price=v*sgn
            left=price.gt(price.shift().rolling(w).max()) & atr.gt(0) & (np.arange(len(b))>=14)
            candidate=left.shift(w,fill_value=False)
            pivot=v.shift(w)
            held=price.shift(w).ge(price.rolling(w).max())
            move=sgn*(pivot-b.close)/atr.shift(w).replace(0,np.nan)
            limit=threshold.shift(w)
            ok=candidate & held & move.ge(limit)
            key=scale+'_'+side
            audit[key+'_price']=pivot.where(ok)
            if scale=='major':
                audit['developing_'+side]=v.where(left)
                audit[side+'_test']=np.select([ok,candidate & ~held,candidate],
                    ['confirmed','superseded','insufficient displacement'],default='')
                audit[side+'_move']=move.where(candidate)
                audit[side+'_required']=limit.where(candidate)
                audit[side+'_tested_price']=pivot.where(candidate)
                audit[side+'_origin']=b.index.to_series().shift(w).where(candidate)
            if scale!='micro' and ok.any():
                pos=np.flatnonzero(ok)
                parts.append(pd.DataFrame(dict(pivot_close=b.index[pos-w],confirmed_at=b.index[pos],side=side,
                      price=pivot.iloc[pos].values,scale=scale,strength_atr=move.iloc[pos].values,delay_bars=w)))
    if parts:
        s=pd.concat(parts,ignore_index=True).sort_values(['confirmed_at','pivot_close','scale','side']).reset_index(drop=True)
        prev=s.groupby(['scale','side']).price.shift()
        diff=s.price-prev
        s['classification']=np.select([prev.isna(),diff.abs()<=s.price.abs()*.0001,s.side.eq('high') & diff.gt(0),s.side.eq('high'),diff.gt(0)],['INITIAL','EQUAL','HH','LH','HL'],default='LL')
        s=s[COLS]
    else:
        s=pd.DataFrame({c:pd.Series(dtype='datetime64[ns, UTC]' if c in ('confirmed_at','pivot_close') else 'object') for c in COLS})
    return s,audit

def explain(out,audit):
    q=out.join(audit)
    speed=q.momentum_atr
    q['acceleration']=speed-speed.shift(5)
    down=q.trend.eq('bearish') & speed.le(-1)
    up=q.trend.eq('bullish') & speed.ge(1)
    q['impulse']=np.select([down & q.acceleration.lt(0),up & q.acceleration.gt(0),down,up],
        ['bearish acceleration','bullish acceleration','bearish continuation','bullish continuation'],default='mixed')
    q['original_context']=q.context
    mask=(up|down)&q.context.isin(['weakening_candidate','mixed','aligned','pullback_candidate'])
    q.loc[mask,'context']=q.loc[mask,'impulse']
    for scale in ['major','minor']:
        ev=q[scale+'_smc']
        pending=ev.str.startswith('CHoCH_candidate')
        confirmed=q[scale+'_mss'].ne('none')
        q[scale+'_audit']=np.select([confirmed,pending,ev.str.startswith('unclassified'),ev.str.startswith('opposing')],
            ['MSS confirmed','CHoCH candidate awaiting continuation BOS','No directional Dow trend before break','Opposing break without protected-level confirmation'],default='')
    return q
