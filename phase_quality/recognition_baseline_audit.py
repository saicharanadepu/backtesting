"""Research-only candidate integrity and blind review sampling; no detector changes."""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd

def audit(p):
    rows=[];flags=[]
    for name,g in p.groupby('pattern'):
        g=g.sort_values('detected_at').copy()
        same_cols=['side','upper','lower']
        repeated=g.duplicated(same_cols,keep=False)
        # only flag overlapping intervals with identical boundaries; no automatic suppression
        overlap_ids=set()
        for _,h in g[repeated].groupby(same_cols):
            previous=None
            for v in h.sort_values('start').itertuples():
                if previous is not None and v.start<=previous.end:
                    overlap_ids.update([previous.Index,v.Index])
                if previous is None or v.end>previous.end:previous=v
        for i in sorted(overlap_ids):flags.append(g.loc[i].to_dict())
        rows.append(dict(pattern=name,candidates=len(g),
                         invalid_time=int(((g.start>g.end)|(g.end>g.detected_at)).sum()),
                         invalid_geometry=int((~np.isfinite(g.upper)|~np.isfinite(g.lower)|(g.upper<=g.lower)).sum()),
                         repeated_geometry_occurrences=int(g.duplicated(same_cols).sum()),
                         exact_interval_duplicates=int(g.duplicated(same_cols+['start','end']).sum()),
                         overlapping_same_geometry_records=len(overlap_ids)))
    return pd.DataFrame(rows),pd.DataFrame(flags)

def sample(p,seed=176):
    # Stratify the detected sample; distinct random market sample is needed for recall.
    rng=np.random.default_rng(seed); rows=[]
    for (_,year),g in p.groupby(['pattern',p.detected_at.dt.year]):
        rows.append(g.sample(min(12,len(g)),random_state=int(rng.integers(2**31-1))))
    labels=pd.concat(rows).sample(frac=1,random_state=seed).reset_index(drop=True)
    labels['blind_id']=[f'P2-{i+1:04}' for i in range(len(labels))]
    key=labels[['blind_id','pattern','detected_at','start','end','side','upper','lower']]
    blind=key[['blind_id','detected_at']].copy()
    blind['review_label']='';blind['reviewer']='';blind['notes']=''
    return key,blind

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('candidates');a.add_argument('out',type=Path);a=a.parse_args()
    p=pd.read_csv(a.candidates,parse_dates=['detected_at','start','end'])
    if not p.index.is_unique:raise ValueError('candidate index must be unique')
    s,f=audit(p);k,b=sample(p)
    a.out.mkdir(parents=True,exist_ok=False)
    for name,d in [('baseline_summary',s),('duplicate_review',f),('blind_key',k),('blind_manifest',b)]:d.to_csv(a.out/(name+'.csv'),index=False)
    print(s.to_string(index=False));print('blind candidate reviews:',len(b))
