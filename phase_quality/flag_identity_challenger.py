"""Conservative research-only exact anchor dedup for flag candidates.
Use only candles closed by candidate detection; do not change frozen detectors.
"""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
FLAGS={'Bull Flag Continuation','Bear Flag Continuation'}
def dedup(p,b):
    kept=[];audit=[];seen={}
    for i,r in p.sort_values('detected_at',kind='stable').iterrows():
        if r.pattern not in FLAGS:
            kept.append(i);continue
        if r.start>r.end or r.end>r.detected_at:
            raise ValueError('noncausal candidate')
        q=b.loc[r.start:r.end]
        hi=q.index[np.isclose(q.high,r.upper,atol=1e-8,rtol=0)]
        lo=q.index[np.isclose(q.low,r.lower,atol=1e-8,rtol=0)]
        if len(hi)!=1 or len(lo)!=1:
            kept.append(i);continue # ambiguous anchor: never suppress
        key=(r.pattern,r.side,hi[0],lo[0],r.upper,r.lower)
        old=seen.get(key)
        if old is not None:
            # Reappearance after a confirmed close outside either boundary is not automatically a duplicate.
            intervening=b.loc[(b.index>old.detected_at)&(b.index<=r.detected_at),'close']
            reset=bool(((intervening>r.upper)|(intervening<r.lower)).any())
            if r.start<=old.end and not reset:
                audit.append(dict(review_id=r.review_id,retained_review_id=old.review_id,pattern=r.pattern,detected_at=r.detected_at,high_origin=hi[0],low_origin=lo[0],reason='same_unique_anchors_overlapping_no_closing_break'))
                continue
        kept.append(i);seen[key]=r
    return p.loc[kept].copy(),pd.DataFrame(audit,columns=['review_id','retained_review_id','pattern','detected_at','high_origin','low_origin','reason'])
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('candidates');a.add_argument('candles');a.add_argument('out',type=Path);a=a.parse_args()
    p=pd.read_csv(a.candidates,parse_dates=['start','end','detected_at']);b=pd.read_csv(a.candles,parse_dates=['utc_close']).set_index('utc_close')
    k,d=dedup(p,b);a.out.mkdir(exist_ok=False,parents=True)
    d.to_csv(a.out/'suppressed.csv',index=False)
    summary=pd.concat([p.pattern.value_counts().rename('baseline'),k.pattern.value_counts().rename('challenger')],axis=1).assign(suppressed=lambda q:q.baseline-q.challenger)
    summary.to_csv(a.out/'summary.csv');print(summary)
    cut=pd.Timestamp('2021-06-30',tz='UTC');kp,dp=dedup(p[p.detected_at<=cut],b.loc[:cut])
    pd.testing.assert_frame_equal(kp,k[k.detected_at<=cut]);pd.testing.assert_frame_equal(dp.reset_index(drop=True),d[d.detected_at<=cut].reset_index(drop=True))
    print('prefix passed:',len(kp),'kept',len(dp),'suppressed')
