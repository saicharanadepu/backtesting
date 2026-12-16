"""Causal structural lifecycle experiment; no trade signals."""
import pandas as pd
import numpy as np

def prepare(s,e):
    return ({t:list(g.itertuples()) for t,g in e.groupby('time')}, list(s[s.scale=='major'].sort_values('confirmed_at').itertuples()))

def lifecycle(x,b,s,e,expiry,prepared=None):
    groups,swings=prepare(s,e) if prepared is None else prepared
    pending=None; rows=[]; j=0; levels={}
    for i,r in enumerate(x.itertuples()):
        t=r.Index; c=r.close; ev=groups.get(t,[]); event='none'; age=0; origin=pd.NaT; level=np.nan; fresh=False; displacement=False
        while j<len(swings) and swings[j].confirmed_at<t:
            a=swings[j]; j+=1
            if a.side not in levels or a.pivot_close>levels[a.side].pivot_close: levels[a.side]=a
        if pending is None and r.invalidation:
            old=r.previous_direction; side='high' if old=='bearish' else 'low'; pending=(i,t,old,r.previous_protected,side); event='invalidation'
        if pending is not None:
            k,origin,old,level,side=pending; age=i-k; sign=1 if side=='high' else -1
            fresh=any(a.side==side and a.scale=='major' and a.mode=='close' and a.pivot_close>origin and a.confirmed_at>origin for a in ev)
            displacement=any(a.side==side and a.mode=='displacement' for a in ev)
            if age>0:
                if sign*(c-level)<0: event='failed_break_reclaim'; pending=None
                elif fresh: event='fresh_structure_reversal_candidate'; pending=None
                elif age>=expiry: event='expired_unresolved'; pending=None
        strong='low' if r.direction=='bullish' else 'high' if r.direction=='bearish' else 'unknown'
        rows.append((event,'pending' if pending else 'inactive',age,origin,level,fresh,displacement,strong,levels['high'].price if 'high' in levels else np.nan,levels['low'].price if 'low' in levels else np.nan))
    return pd.DataFrame(rows,index=x.index,columns=['new_event','new_lifecycle','age','origin','broken_level','fresh_break','displacement','protected_side_proxy','major_high','major_low'])
