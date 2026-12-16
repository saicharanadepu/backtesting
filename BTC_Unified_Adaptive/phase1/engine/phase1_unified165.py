"""Causal authoritative MSS overlay. Legacy events retained for comparison."""
import pandas as pd
import numpy as np

def annotate(q):
    pending=None; rows=[]; known={}
    for r in q['close trend major_smc major_level momentum major_high_price major_high_origin major_low_price major_low_origin authoritative_choch authoritative_choch_level'.split()].itertuples():
        t=r.Index
        event='none'; audit='none'; origin=pd.NaT; level=np.nan
        ch=r.authoritative_choch
        if ch in ('CHoCH_candidate_up','CHoCH_candidate_down'):
            pending=(t,1 if ch.endswith('_up') else -1,float(r.authoritative_choch_level)); audit='opened'
        if pending:
            origin,sign,level=pending
            if sign*(r.close-level)<0:
                audit='reclaimed'; pending=None
            elif t>origin:
                side='high' if sign==1 else 'low'; direction='up' if sign==1 else 'down'
                # BOS must break a pivot formed AND confirmed after invalidation.
                # Track the latest confirmed pivot from earlier bars only.
                p=known.get(side)
                if ('BOS_'+direction in str(r.major_smc).split('|') and p is not None and p[0]>origin and p[1]>origin and pd.notna(r.major_level) and np.isclose(r.major_level,p[2],rtol=1e-9,atol=1e-8) and sign*(r.close-p[2])>0 and sign*r.momentum>0 and r.trend==('bullish' if sign==1 else 'bearish')):
                    event=direction; audit='confirmed'; pending=None
                else: audit='waiting'
        rows.append((event,audit,origin,level))
        for side in ('high','low'):
            price=getattr(r,'major_'+side+'_price'); pivot=getattr(r,'major_'+side+'_origin')
            if pd.notna(price) and pd.notna(pivot): known[side]=(pd.Timestamp(pivot),t,float(price))
    a=pd.DataFrame(rows,index=q.index,columns=['authoritative_mss','authoritative_mss_audit','authoritative_mss_origin','authoritative_mss_guard']); a.authoritative_mss_origin=pd.to_datetime(a.authoritative_mss_origin,utc=True)
    return q.join(a)
