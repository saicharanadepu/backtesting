"""Experimental causal MSS lifecycle with immutable first-observed pivot confirmation."""
import pandas as pd
import numpy as np

def annotate(q):
    pending=None; known={}; rows=[]
    for r in q['close trend major_smc major_level momentum major_high_price major_high_origin major_low_price major_low_origin authoritative_choch authoritative_choch_level'.split()].itertuples():
        t=r.Index
        event='none'; audit='none'; origin=pd.NaT; level=np.nan; guard=np.nan; replaced=pd.NaT
        ch=r.authoritative_choch
        if ch in ('CHoCH_candidate_up','CHoCH_candidate_down'):
            if pending is not None: replaced=pending[0]
            pending=(t,1 if ch.endswith('_up') else -1,float(r.authoritative_choch_level)); audit='opened'
        if pending is not None:
            origin,sign,level=pending
            direction='up' if sign==1 else 'down'; target='bullish' if sign==1 else 'bearish'; prior='bearish' if sign==1 else 'bullish'
            p=known.get('high' if sign==1 else 'low'); g=known.get('low' if sign==1 else 'high')
            if g is not None and g[0]>origin: guard=g[2]
            if t>origin:
                if r.trend==prior or (pd.notna(guard) and sign*(r.close-guard)<0):
                    audit='invalidated'; pending=None
                elif (p is not None and p[0]>origin and p[1]>origin and 'BOS_'+direction in str(r.major_smc).split('|') and pd.notna(r.major_level) and np.isclose(r.major_level,p[2],rtol=1e-9,atol=1e-8) and sign*(r.close-p[2])>0 and sign*(r.close-level)>0 and sign*r.momentum>0 and r.trend==target):
                    event=direction; audit='confirmed'; pending=None
                elif sign*(r.close-level)<0: audit='soft_reclaim'
                else: audit='waiting'
        rows.append((event,audit,origin,level,guard,replaced))
        for side in ('high','low'):
            price=getattr(r,'major_'+side+'_price'); pivot=getattr(r,'major_'+side+'_origin')
            if pd.notna(price) and pd.notna(pivot):
                identity=(pd.Timestamp(pivot),float(price))
                old=known.get(side)
                if old is None or (old[0],old[2])!=identity:
                    known[side]=(identity[0],t,identity[1])
    a=pd.DataFrame(rows,index=q.index,columns=['mss168','mss168_audit','mss168_origin','mss168_level','mss168_guard','mss168_superseded_origin'])
    for c in ('mss168_origin','mss168_superseded_origin'): a[c]=pd.to_datetime(a[c],utc=True)
    return q.join(a)
