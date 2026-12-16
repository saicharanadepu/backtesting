"""Controlled one-factor experiments. Train/validation selection, frozen holdout."""
import numpy as np
import pandas as pd
from local_geometry_entries import simulate_entries
from trade_execution_policy import enforce
from research_versions.v39_multi import stats

POLICIES=[('baseline',{}),('hold_12_bars',{'bars':12}),('hold_24_bars',{'bars':24}),('hold_48_bars',{'bars':48}),('buffer_010',{'buffer':.1}),('buffer_050',{'buffer':.5}),('risk_cap_3',{'max_risk':3}),('sweep_stop',{'sweep_stop':True}),('structure_target',{'structure_target':True}),('break_even',{'break_even':True}),('trailing',{'trail':True}),('delayed',{'delay':True})]

def run(frame,formation,pattern,step,cuts,horizon,check_cancel):
    from research_versions.discovery import split
    rows=[]; groups={}; selected=[]; held=[]
    for name,opts in POLICIES:
        check_cancel(); kw=dict(opts); bars=kw.pop('bars',horizon); kw.setdefault('buffer',.25)
        raw=simulate_entries(frame,formation,rr=2,horizon=bars,nearest=True,**kw)
        raw['formation_id']=raw.pattern.astype(int); raw['pattern']=pattern
        for (side,method),q in raw[raw.method.isin(['Early','Breakout','Retest','Delayed'])].groupby(['side','method']):
            for fold,a,b in zip(('train','validation'),cuts,cuts[1:]):
                e=enforce(split(q,a,b,step))[0]; m=stats(e)
                rows.append(dict(pattern=pattern,side=side,method=method,policy=name,fold=fold,horizon_bars=bars,timeouts=int(e.status.eq('TIMEOUT').sum()),**m))
                groups.setdefault((side,method,name),{})[fold]=m
            groups[(side,method,name)]['raw']=q
    for side,method in sorted({(k[0],k[1]) for k in groups}):
        eligible=[]
        for (s,m,n),g in groups.items():
            if (s,m)!=(side,method):continue
            t,v=g['train'],g['validation']
            if t['closed']>=20 and v['closed']>=10 and t['net_r']>0 and v['net_r']>0:
                eligible.append((v['net_r']/v['closed'],n,g))
        if not eligible:continue
        _,name,g=max(eligible,key=lambda x:(x[0],x[1])); e=enforce(split(g['raw'],cuts[2],cuts[3],step))[0]
        selected.append(dict(pattern=pattern,side=side,method=method,policy=name,fold='holdout',**stats(e))); held.append(e.assign(policy=name))
    return rows,selected,held
