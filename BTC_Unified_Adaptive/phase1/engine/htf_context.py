"""Closed-bar market context and controlled candidate comparisons."""
import pandas as pd
import numpy as np
from local_geometry_entries import swing_structure_context
from trade_execution_policy import enforce
from research_versions.v39_multi import stats

def context(frame,step):
    if step>=3600 or 3600%step: raise ValueError('HTF experiment requires execution bars dividing 1H')
    f=frame.sort_values('timestamp').reset_index(drop=True)
    g=f.groupby(f.timestamp//3600*3600).agg(open=('open','first'),high=('high','max'),low=('low','min'),close=('close','last'),count=('close','size'),first=('timestamp','min'),last=('timestamp','max')).reset_index()
    g=g[(g['count']==3600//step)&(g['first']==g.timestamp)&(g['last']==g.timestamp+3600-step)].copy().reset_index(drop=True)
    g['htf_state']= 'UNKNOWN'; g['htf_transition']=False
    for _,seg in g.groupby(g.timestamp.diff().ne(3600).cumsum()):
        s=swing_structure_context(seg).swing_structure.to_numpy(); g.loc[seg.index,'htf_state']=s
        prev=None; age=999
        for i,state in zip(seg.index,s):
            if state in ('BULL','BEAR'):
                if prev is not None and prev!=state: age=0
                prev=state
            g.loc[i,'htf_transition']=age<3 and state==prev; age+=1
    g['known']=g.timestamp+3600
    x=pd.DataFrame({'signal_at':f.timestamp,'known':f.timestamp+step})
    x=pd.merge_asof(x,g[['known','htf_state','htf_transition']],on='known',tolerance=3599,direction='backward')
    x['htf_state']=x.htf_state.fillna('UNKNOWN'); x['htf_transition']=x.htf_transition.fillna(False)
    c=f.close; x['pullback_buy']=(c.shift(1)<c.shift(2))&(c>f.high.shift(1)); x['pullback_sell']=(c.shift(1)>c.shift(2))&(c<f.low.shift(1))
    return x.drop(columns='known')

def compare(raw,cuts,step,split,check_cancel):
    rows=[]; evidence=[]
    for (side,method),q in raw.groupby(['side','method']):
        aligned=q.htf_state.eq('BULL' if side==1 else 'BEAR')
        masks={'A_baseline':pd.Series(True,index=q.index),'B_aligned':aligned,'C_pullback':aligned&q['pullback_buy' if side==1 else 'pullback_sell'],'D_transition':aligned&q.htf_transition}
        for name,mask in masks.items():
            check_cancel(); train=enforce(split(q[mask],cuts[0],cuts[1],step))[0]; m=stats(train)
            passed=m['closed']>=20 and m['net_r']>0
            key=dict(pattern=q.pattern.iloc[0],side=side,method=method,approach=name)
            rows.append(dict(**key,fold='train',decision='PASS' if passed else 'REJECT',**m)); evidence.append(train.assign(**{'approach':name,'fold':'train'}))
            if passed:
                val=enforce(split(q[mask],cuts[1],cuts[2],step))[0]; m=stats(val); ok=m['closed']>=10 and m['net_r']>0
                rows.append(dict(**key,fold='validation',decision='PASS' if ok else 'REJECT',**m)); evidence.append(val.assign(approach=name,fold='validation'))
                if ok:
                    h=enforce(split(q[mask],cuts[2],cuts[3],step))[0]; rows.append(dict(**key,fold='holdout',decision='EXPLORATORY_REUSED_PERIOD',**stats(h))); evidence.append(h.assign(approach=name,fold='holdout'))
    return rows,evidence
