import pandas as pd
import numpy as np

def decision(x,e,m):
    close=e[e['mode']=='close']; groups={t:list(g.itertuples()) for t,g in close.groupby('time')}
    confirms={(r.mss_bos_time,r.side,r.time) for r in m[m.mss_bos_time.notna()].itertuples() if r.mode=='close'}
    bytime={}
    for t,side,origin in confirms: bytime.setdefault(t,[]).append((side,origin))
    pending=None; rows=[]
    for i,r in enumerate(x.itertuples()):
        t=r.Index; ev=groups.get(t,[]); event='none'; age=0; origin=pd.NaT; level=np.nan; choch=False; mss=False; fresh=False; limit=40
        if pending is None and r.invalidation:
            pending=[i,t,r.previous_direction,r.previous_protected,False,40]; event='invalidation'
        if pending is not None:
            k,origin,old,level,seen,limit=pending; age=i-k; side='high' if old=='bearish' else 'low'; sign=1 if side=='high' else -1
            choch=any(a.side==side and a.choch_class=='major_invalidation_candidate' for a in ev)
            seen=seen or choch; mss=any(s==side and o>=origin for s,o in bytime.get(t,[]))
            fresh=any(a.side==side and a.scale=='major' and a.pivot_close>origin and a.confirmed_at>origin for a in ev)
            if seen: limit=80
            pending=[k,origin,old,level,seen,limit]
            if age>0:
                if sign*(r.close-level)<0: event='failed_break_reclaim'; pending=None
                elif fresh and (seen or mss): event='reversal_candidate'; pending=None
                elif mss: event='mss_candidate'; pending=None
                elif age>=limit: event='expired_unresolved'; pending=None
            if event=='none' and choch: event='choch_observed'
        rows.append((event,'pending' if pending else 'inactive',age,origin,level,choch,mss,fresh,limit))
    return pd.DataFrame(rows,index=x.index,columns=['new_event','new_lifecycle','age','origin','broken_level','choch','mss','fresh_break','adaptive_limit'])
