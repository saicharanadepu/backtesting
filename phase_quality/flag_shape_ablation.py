"""Diagnostic leave-one-feature-out, no threshold or rule selection."""
import argparse
from pathlib import Path
import pandas as pd
GATES={'pole_efficiency':('>=',.55),'pull_width_ratio':('<=',.65),'pull_direction':('<=',.05),'channel_residual_ratio':('<=',.35),'volatility_ratio':('<=',1.)}
def gate(q):
    return pd.DataFrame({k:q[k].ge(v) if op=='>=' else q[k].le(v) for k,(op,v) in GATES.items()})
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('metrics');p.add_argument('old_labels');p.add_argument('fresh_labels');p.add_argument('out',type=Path);a=p.parse_args()
    q=pd.read_csv(a.metrics);old=pd.read_csv(a.old_labels);fresh=pd.read_csv(a.fresh_labels)
    g=gate(q);o=old.merge(q,on=['detected_at','pattern'],validate='one_to_one');f=fresh.merge(q,on=['detected_at','pattern'],validate='one_to_one')
    result=[]
    for removed in [None]+list(GATES):
        cols=[c for c in GATES if c!=removed]
        record=dict(removed=removed or 'none',all_candidates_passing=int(g[cols].all(axis=1).sum()))
        for name,x in [('old',o),('fresh_selected',f)]:
            passing=gate(x)[cols].all(axis=1)
            for label in ['clear','reject','ambiguous']:record[name+'_'+label+'_passing']=int((passing&x.visual_label.eq(label)).sum())
        result.append(record)
    d=pd.DataFrame(result);d.to_csv(a.out,index=False);print(d.to_string(index=False))
