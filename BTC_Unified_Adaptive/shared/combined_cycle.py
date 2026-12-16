"""Bounded joint policy/confirmation search; holdout never used for selection."""
import json,itertools,hashlib
import pandas as pd
from exit_entry_experiments import POLICIES
from local_geometry_entries import simulate_entries
from trade_execution_policy import enforce
from research_versions.v39_multi import stats

def run(frame,formation,pattern,step,cuts,horizon,features,check_cancel):
    from research_versions.discovery import flags,split
    rows=[]; winners=[]; evidence=[]; misses=[]
    for name,opts in POLICIES:
        check_cancel(); kw=dict(opts); bars=kw.pop('bars',horizon); kw.setdefault('buffer',.25)
        raw=simulate_entries(frame,formation,rr=2,horizon=bars,nearest=True,**kw)
        if raw.empty: continue
        raw['formation_id']=raw.pattern.astype(int); raw['pattern']=pattern
        raw=raw.merge(features,on='signal_at',how='left')
        for (side,method),q in raw.groupby(['side','method']):
            fl=flags(q,side); rules=[()]+[(x,) for x in fl]+list(itertools.combinations(fl,2)); eligible=[]
            for rule in rules:
                check_cancel(); mask=fl[list(rule)].all(axis=1) if rule else pd.Series(True,index=q.index); z=q[mask]
                config=json.dumps(dict(pattern=pattern,side=int(side),method=method,policy=name,options=kw,bars=bars,rule=rule),sort_keys=True)
                cid=hashlib.sha256(config.encode()).hexdigest(); m=stats(enforce(split(z,cuts[0],cuts[1],step))[0]); row=dict(config_id=cid,configuration=config,pattern=pattern,side=side,method=method,policy=name,rule='+'.join(rule) or 'baseline')
                reason='TRAIN_PASS' if m['closed']>=20 and m['net_r']>0 else 'TRAIN_TOO_FEW' if m['closed']<20 else 'TRAIN_NONPOSITIVE'
                rows.append(dict(row,fold='train',decision=reason,**m))
                if reason=='TRAIN_PASS': eligible.append((m['net_r']/m['closed'],row,rule))
            for _,row,rule in sorted(eligible,key=lambda x:(-x[0],x[1]['config_id']))[:8]:
                mask=fl[list(rule)].all(axis=1) if rule else pd.Series(True,index=q.index); z=q[mask]; v=stats(enforce(split(z,cuts[1],cuts[2],step))[0]); ok=v['closed']>=10 and v['net_r']>0
                rows.append(dict(row,fold='validation',decision='VALIDATION_PASS' if ok else 'VALIDATION_REJECT',**v))
                if ok:
                    winners.append((v['net_r']/v['closed'],row,rule,q,mask,bars))
    selected=[]
    for key in sorted({(x[1]['side'],x[1]['method']) for x in winners}):
        _,row,rule,q,mask,bars=max((x for x in winners if (x[1]['side'],x[1]['method'])==key),key=lambda x:(x[0],x[1]['config_id']))
        for fold,a,b in zip(('train','validation','holdout'),cuts,cuts[1:]):
            e=enforce(split(q[mask],a,b,step))[0]; selected.append(dict(row,fold=fold,**stats(e)))
            if not e.empty:
                from deep_pattern_research import evidence as audit
                d=audit(frame,e.assign(fold=fold),step,bars,cuts)
                if not d.empty: evidence.append(d.assign(config_id=row['config_id'],policy=row['policy'],rule=row['rule']))
            rejected=split(q[~mask],a,b,step); rejected=rejected[rejected.net_r.gt(0)]
            if not rejected.empty: misses.append(rejected.assign(config_id=row['config_id'],fold=fold,reason='confirmation_rejected_counterfactual'))
    return rows,selected,evidence,misses
