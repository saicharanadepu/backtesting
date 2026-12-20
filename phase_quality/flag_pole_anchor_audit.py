"""Audit existing candidate windows against frozen confirmed swing anchors.
This is diagnostic, not a detector. Legacy candidate windows only establish audit scope.
"""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
from flag_identity_challenger import FLAGS

def events(s):
    rows=[]
    for scale in ('micro','minor','major'):
        for kind,side in [('high',1),('low',-1)]:
            o=f'{scale}_{kind}_origin';p=f'{scale}_{kind}_price'
            for t,r in s.loc[s[o].notna(),[o,p]].iterrows():
                if r[o]>=t:raise ValueError('unconfirmed origin')
                rows.append((scale,side,r[o],t,float(r[p])))
    return pd.DataFrame(rows,columns=['scale','side','origin','confirmed','price']).sort_values('confirmed')

def anchors(p,ev):
    records=[]
    for scale,g in ev.groupby('scale'):
        g=g.sort_values('confirmed');ct=pd.DatetimeIndex(g.confirmed)
        for r in p[p.pattern.isin(FLAGS)].itertuples():
            # Prior confirmations only. Any in-window origin must confirm in-window.
            lo=ct.searchsorted(r.start);hi=ct.searchsorted(r.detected_at,side='right')
            q=g.iloc[lo:hi];q=q[(q.origin>=r.start)&(q.origin<=r.end)].sort_values('origin')
            status='no_complete_triplet';selected=None
            # Latest directional extreme with immediately adjacent opposite pivots.
            v=list(q.itertuples())
            for j in range(len(v)-2):
                a,b,c=v[j:j+3]
                if (a.side,b.side,c.side)!=(-r.side,r.side,-r.side):continue
                if not a.origin<b.origin<c.origin:continue
                span=r.side*(b.price-a.price);retr=r.side*(b.price-c.price)
                if span<=0 or retr<=0:continue
                if retr>=span:continue
                selected=(a,b,c,span,retr);status='complete_triplet'
            rec=dict(review_id=r.review_id,pattern=r.pattern,scale=scale,decision=r.detected_at,status=status)
            if selected:
                a,b,c,span,retr=selected
                rec.update(pole_start=a.origin,pole_end=b.origin,pullback_end=c.origin,last_confirmed=max(a.confirmed,b.confirmed,c.confirmed),pole_size=span,retracement=retr/span)
            records.append(rec)
    return pd.DataFrame(records)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('candidates');a.add_argument('origins');a.add_argument('out',type=Path);a=a.parse_args()
    p=pd.read_csv(a.candidates,parse_dates=['start','end','detected_at'])
    cols=[f'{scale}_{side}_origin' for scale in ('micro','minor','major') for side in ('high','low')]
    s=pd.read_csv(a.origins,parse_dates=['timestamp']+cols).set_index('timestamp')
    e=events(s);d=anchors(p,e);a.out.mkdir(exist_ok=False,parents=True)
    d.to_csv(a.out/'anchor_audit.csv',index=False)
    summary=d.groupby(['pattern','scale','status']).size().unstack(fill_value=0)
    summary['complete_pct']=100*summary.complete_triplet/summary.sum(axis=1)
    summary.to_csv(a.out/'summary.csv');print(summary)
    cut=pd.Timestamp('2021-06-30',tz='UTC');z=anchors(p[p.detected_at<=cut],e[e.confirmed<=cut])
    pd.testing.assert_frame_equal(z.reset_index(drop=True),d[d.decision<=cut].reset_index(drop=True));print('prefix passed',len(z))
