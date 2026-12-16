
"""V1.1 additive regime research; existing V1.0 decisions remain unchanged."""
import pandas as pd
import numpy as np
from trade_execution_policy import enforce
from research_versions.v39_multi import stats

def classify(f):
    valid=f[['trend','slope','momentum']].notna().all(axis=1)
    return pd.Series(np.select([
        valid & (f.trend>0.5)&(f.slope>0.05)&f.structure.eq('BULL'),
        valid & (f.trend<-.5)&(f.slope<-.05)&f.structure.eq('BEAR'),
        valid & (f.trend.abs()<=.5)&(f.slope.abs()<=.05)
    ],['UPTREND','DOWNTREND','CONSOLIDATION'],default='UNCERTAIN'),index=f.index)

def evaluate(raw, cuts, step, flags, split, check_cancel):
    results=[]; evidence=[]
    for (side,method,regime),q in raw.groupby(['side','method','research_regime']):
        if regime=='UNCERTAIN': continue
        fl=flags(q,side)
        rules=['baseline']+list(fl.columns)
        candidates=[]
        for rule in rules:
            check_cancel()
            z=q if rule=='baseline' else q[fl[rule]]
            t=enforce(split(z,cuts[0],cuts[1],step))[0]
            m=stats(t)
            reason='TRAIN_TOO_FEW' if m['closed']<20 else 'TRAIN_NONPOSITIVE' if m['net_r']<=0 else 'TRAIN_PASS'
            key=dict(pattern=q.pattern.iloc[0],side=side,method=method,regime=regime,rule=rule)
            results.append(dict(**key,fold='train',decision=reason,**m))
            if reason!='TRAIN_PASS': continue
            v=enforce(split(z,cuts[1],cuts[2],step))[0]
            m=stats(v)
            reason='VALIDATION_TOO_FEW' if m['closed']<10 else 'VALIDATION_NONPOSITIVE' if m['net_r']<=0 else 'VALIDATION_PASS'
            results.append(dict(**key,fold='validation',decision=reason,**m))
            if reason=='VALIDATION_PASS': candidates.append((m['net_r']/m['closed'],rule,z,key))
        if candidates:
            _,rule,z,key=max(candidates,key=lambda x:x[0])
            h=enforce(split(z,cuts[2],cuts[3],step))[0]
            results.append(dict(**key,fold='holdout',decision='FROZEN_TEST',**stats(h)))
            evidence.append(h.assign(research_rule=rule))
    return results,evidence
