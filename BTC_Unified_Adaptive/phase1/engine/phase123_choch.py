"""Experimental CHoCH overlay; baseline BOS events are unchanged."""
import numpy as np
import pandas as pd
from phase122 import classify
from phase122_lifecycle import lifecycle

def prior_context(b,s,major):
    life=lifecycle(b,major,s,"major")
    return life.set_index("time")[["trend","protected_level"]].shift(1)

def annotate(b,s,x,prior=None):
    x=x.copy()
    if prior is None: prior=prior_context(b,s,classify(b,s,"major"))
    x['major_trend_before']=x.time.map(prior.trend)
    x['protected_before']=x.time.map(prior.protected_level)
    x['close']=x.time.map(b.close); x['high']=x.time.map(b.high); x['low']=x.time.map(b.low)
    up=x.side.eq('high'); opposing=(up & x.major_trend_before.eq('bearish'))|(~up & x.major_trend_before.eq('bullish'))
    crossed=np.where(up,x.close>x.protected_before,x.close<x.protected_before)
    closed=np.where(up,x.close>x.level,x.close<x.level)
    x['choch_class']=np.select([~closed,opposing & crossed,opposing & x.scale.eq('minor'),opposing,x.event.eq('BOS'),x.event.eq('opposing_break')],['wick_only','major_invalidation_candidate','internal_pullback_candidate','opposing_major_unconfirmed','continuation','local_opposing_break'],default='unresolved')
    return x

def outcomes(b,x,horizon=10):
    x=x.copy(); pos=b.index.get_indexer(x.time); close=b.close.to_numpy(); labels=[]
    for i,side,level,atr in zip(pos,x.side,x.level,x.atr):
        if i<0 or i+horizon>=len(b) or not np.isfinite(atr) or atr<=0: labels.append('censored'); continue
        sign=1 if side=='high' else -1; result='neither'
        for c in close[i+1:i+horizon+1]:
            if sign*(c-level)<0: result='reclaimed_first'; break
            if sign*(c-close[i])>=atr: result='followthrough_first'; break
        labels.append(result)
    x['outcome_10_bars']=labels; return x
