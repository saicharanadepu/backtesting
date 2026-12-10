"""V4.2 exploratory fusion of positive V4.0 replay concepts."""
import itertools,io,zipfile
from pathlib import Path
import numpy as np
import pandas as pd
from local_geometry_entries import simulate_entries
from research_versions.v39_multi import context,stats
from trade_execution_policy import enforce

# Frozen from the supplied V4.0 individual report; not validated champions.
GROUPS={
 ('Ascending Channel','Breakout',1): [('momentum',.25),('displacement',.25),('both',.25),('momentum',.1),('displacement',.1),('displacement_mixed',.25)],
 ('Resistance to Support Flip','Breakout',1): [('displacement',.25),('displacement_mixed',.25)],
 ('Accumulation Breakout','Breakout',1): [('displacement_mixed',.25)],
 ('Bull Flag Continuation','Breakout',1): [('displacement_mixed',.25)],
 ('Bull Flag Continuation','Early',1): [('displacement',.25)]
}
def run(frame,found,step,start,end,tf,report_dir,check_cancel):
    import streamlit as st
    if tf!='15M' or (start,end)!=(1593475200,1640995200):
        st.warning('V4.1 discovery requires original 15M June 30 2020–December 31 2021 scope.')
        return
    path=Path(report_dir); path.mkdir(parents=True,exist_ok=True)
    frame=frame[frame.timestamp+step<=end].reset_index(drop=True)
    indexed=found[found.pattern.isin({k[0] for k in GROUPS})].reset_index(drop=True).copy()
    if indexed.empty: return
    names=indexed.pattern.to_dict(); indexed['pattern']=indexed.index.astype(str)
    o,h,l,c=[frame[k].astype(float) for k in ('open','high','low','close')]
    atr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1).rolling(14).mean()
    f=pd.DataFrame({'signal_at':frame.timestamp,'momentum':c-c.shift(3)>=.5*atr,'displacement':(c-o>=.7*atr)&(c>c.shift())})
    ctx=context(frame,step,14400)
    ctx['mixed']=ctx.swing_structure.eq('MIXED') & ~ctx.recent_event.astype(str).str.contains('CHOCH',case=False,na=False)
    bases={}
    for b in (.25,.1):
        check_cancel()
        q=simulate_entries(frame,indexed,buffer=b).merge(f,on='signal_at',how='left',validate='many_to_one')
        q['formation_id']=q.pattern.astype(int); q['pattern']=q.formation_id.map(names)
        q=q[(q.signal_at>=start)&(q.entry_at<end)].copy()
        q.loc[q.exit_at>=end,'status']='CENSORED'; q.loc[q.status.eq('CENSORED'),'net_r']=np.nan
        q['known_at']=q.signal_at+step
        bases[b]=pd.merge_asof(q.sort_values('known_at'),ctx[['available','mixed']].sort_values('available'),left_on='known_at',right_on='available',direction='backward',tolerance=14399)
    from itertools import product
    candidates=[
      ('Ascending Channel','Breakout',1,'momentum',.25),
      ('Ascending Channel','Breakout',1,'both_mixed',.25),
      ('Resistance to Support Flip','Breakout',1,'displacement',.25),
      ('Accumulation Breakout','Breakout',1,'displacement_mixed',.25),
      ('Bull Flag Continuation','Breakout',1,'displacement_mixed',.25),
      ('Bull Flag Continuation','Early',1,'displacement',.25)]
    pools={}; metrics={}
    for i,(pattern,method,side,rule,b) in enumerate(candidates):
        q=bases[b]; g=q[(q.pattern==pattern)&(q.method==method)&(q.side==side)].copy()
        if rule.startswith('both'): g=g[g.momentum.fillna(False)&g.displacement.fillna(False)]
        elif rule.startswith('momentum'): g=g[g.momentum.fillna(False)]
        elif rule.startswith('displacement'): g=g[g.displacement.fillna(False)]
        if rule.endswith('mixed'): g=g[g.mixed.fillna(False)]
        g=g.assign(configuration_id=str(i))
        g=g.sort_values(['entry_at','signal_at','formation_id','method'],kind='stable').drop_duplicates(['entry_at','side'])
        executed,_=enforce(g) if len(g) else (g,None)
        pools[i]=g; metrics[i]=stats(executed)
    pd.DataFrame([dict(id=i,pattern=p,method=m,side=s,rule=r,buffer_atr=b,**metrics[i]) for i,(p,m,s,r,b) in enumerate(candidates)]).to_csv(path/'v42_candidates.csv',index=False)
    rows=[]; best=None; best_trades=None; best_audit=None; control=None
    choices=[tuple(x for x in (a,*rest) if x is not None) for a in (None,0,1) for rest in product(*[(None,i) for i in range(2,6)])]
    choices=[x for x in choices if x]
    progress=st.progress(0.)
    for n,ids in enumerate(choices):
        check_cancel()
        for priority in ('chronological','net_r','expectancy','profit_factor'):
            pool=pd.concat([pools[i] for i in ids],ignore_index=True)
            if pool.empty: continue
            def score(i):
                m=metrics[int(i)]
                return 0 if priority=='chronological' else m['net_r'] if priority=='net_r' else m['net_r']/max(1,m['closed']) if priority=='expectancy' else m['profit_factor']
            pool['priority']=pool.configuration_id.map(score).fillna(-np.inf)
            pool=pool.sort_values(['entry_at','priority','signal_at','configuration_id'],ascending=[True,False,True,True],kind='stable').drop_duplicates(['entry_at','side'])
            executed,audit=enforce(pool)
            row=dict(members=','.join(map(str,ids)),priority=priority,**stats(executed))
            rows.append(row)
            if ids==(0,2,3,4,5) and priority=='net_r': control=row
            if row['closed']>=50 and row['profit_factor']>=1.2 and row['net_r']>0 and (best is None or row['net_r']>best['net_r']):
                best=row; best_trades=executed.copy(); best_audit=audit.copy()
        progress.progress((n+1)/len(choices))
    report=pd.DataFrame(rows)
    report.to_csv(path/'v42_portfolios.csv',index=False)
    if control: pd.DataFrame([control]).to_csv(path/'v42_control.csv',index=False)
    if best is not None:
        pd.DataFrame([best]).to_csv(path/'v42_best.csv',index=False)
        best_trades.to_csv(path/'v42_best_trades.csv',index=False)
        best_audit.to_csv(path/'v42_best_audit.csv',index=False)
        best_trades.groupby('status').net_r.agg(['count','sum','mean']).to_csv(path/'v42_exit_diagnostics.csv')
        st.write('Exploratory best',best)
    else: st.warning('No portfolio met minimum 50 closed trades, PF 1.2 and positive net R.')
    st.dataframe(report.sort_values('net_r',ascending=False),hide_index=True)
    st.caption('In-sample selection only. Priorities resolve simultaneous entries; no preemption. Holding-period changes are not tested in this version.')
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
        for p in path.glob('v42_*.csv'): z.write(p,p.name)
    st.download_button('Download V4.2 results',buf.getvalue(),'V42_15M.zip')
