"""Conservative swing-aware identity challenger; no frozen-engine changes.
Retain ambiguous fresh pullbacks, even without confirmed pivots.
"""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
from flag_identity_challenger import FLAGS

def dedup(p,b,s):
    kept=[];audit=[];seen={}
    for i,r in p.sort_values('detected_at',kind='stable').iterrows():
        if r.pattern not in FLAGS:
            kept.append(i);continue
        if r.start>r.end or r.end>r.detected_at:raise ValueError('noncausal candidate')
        q=b.loc[r.start:r.end]
        hi=q.index[np.isclose(q.high,r.upper,atol=1e-8,rtol=0)]
        lo=q.index[np.isclose(q.low,r.lower,atol=1e-8,rtol=0)]
        if len(hi)!=1 or len(lo)!=1:
            kept.append(i);continue
        key=(r.pattern,r.side,hi[0],lo[0],r.upper,r.lower)
        old=seen.get(key)
        if old is not None and r.start<=old.end:
            interim=b.loc[old.detected_at:r.detected_at]
            after=interim.iloc[1:]
            origin_cols=[f'{scale}_{side}_origin' for scale in ('micro','minor') for side in ('high','low')]
            events=s.loc[(s.index>old.detected_at)&(s.index<=r.detected_at),origin_cols]
            # Only confirmed, newly originated pivots count; a new pivot is uncertainty, not proof of a new pattern.
            new_pivot=bool((events>old.detected_at).any().any())
            boundary_break=bool(((after.close>r.upper)|(after.close<r.lower)).any())
            trend_close=r.side*interim.close
            counter=trend_close.cummax()-trend_close
            # Same frozen adaptive threshold and ATR scale, used as a conservative uncertainty veto.
            meaningful_pullback=bool((counter.iloc[1:]>=after.atr*after.micro_threshold).any())
            missing=bool(after[['atr','micro_threshold']].isna().any().any())
            if not (new_pivot or boundary_break or meaningful_pullback or missing):
                audit.append(dict(review_id=r.review_id,retained_review_id=old.review_id,pattern=r.pattern,detected_at=r.detected_at,reason='same_anchors_no_new_pivot_or_adaptive_pullback'))
                continue
        kept.append(i);seen[key]=r
    return p.loc[kept].copy(),pd.DataFrame(audit,columns=['review_id','retained_review_id','pattern','detected_at','reason'])

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('candidates');a.add_argument('candles');a.add_argument('origins');a.add_argument('context');a.add_argument('out',type=Path);a.add_argument('--frozen-engine',type=Path,required=True);a=a.parse_args()
    import sys
    sys.path.insert(0,str(a.frozen_engine.resolve()))
    from momentum138 import features
    p=pd.read_csv(a.candidates,parse_dates=['start','end','detected_at']);b=pd.read_csv(a.candles,parse_dates=['utc_close']).set_index('utc_close')
    cols=[f'{scale}_{side}_origin' for scale in ('micro','minor') for side in ('high','low')]
    s=pd.read_csv(a.origins,parse_dates=['timestamp']+cols).set_index('timestamp')
    f=pd.read_csv(a.context,parse_dates=['timestamp'],usecols=['timestamp','micro_threshold']).set_index('timestamp')
    b['atr']=features(b).atr;b['micro_threshold']=f.micro_threshold
    k,d=dedup(p,b,s);a.out.mkdir(exist_ok=False,parents=True)
    d.to_csv(a.out/'suppressed.csv',index=False)
    summary=pd.concat([p.pattern.value_counts().rename('baseline'),k.pattern.value_counts().rename('challenger')],axis=1).assign(suppressed=lambda q:q.baseline-q.challenger)
    summary.to_csv(a.out/'summary.csv');print(summary)
    cut=pd.Timestamp('2021-06-30',tz='UTC');kp,dp=dedup(p[p.detected_at<=cut],b.loc[:cut],s.loc[:cut])
    pd.testing.assert_frame_equal(kp,k[k.detected_at<=cut]);pd.testing.assert_frame_equal(dp.reset_index(drop=True),d[d.detected_at<=cut].reset_index(drop=True))
    print('prefix passed:',len(kp),'kept',len(dp),'suppressed')
