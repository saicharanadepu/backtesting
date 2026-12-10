"""V4.1 exploratory fusion of positive V4.0 replay concepts."""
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
    rows=[]; ledgers=[]; champions=[]; configs=[]
    for (pattern,method,side),originals in GROUPS.items():
        check_cancel()
        # Only Ascending Channel demonstrated positive momentum and tighter stop independently.
        trials=set(originals)
        if pattern=='Ascending Channel':
            trials.update([('both',.1),('both_mixed',.25),('both_mixed',.1),('displacement_mixed',.1),('momentum_mixed',.25),('momentum_mixed',.1)])
        trials.add(('none',.25))
        evaluated=[]
        for rule,b in sorted(trials):
            check_cancel()
            q=bases[b]; g=q[(q.pattern==pattern)&(q.method==method)&(q.side==side)].copy()
            if rule.startswith('both'): g=g[g.momentum.fillna(False)&g.displacement.fillna(False)]
            elif rule.startswith('momentum'): g=g[g.momentum.fillna(False)]
            elif rule.startswith('displacement'): g=g[g.displacement.fillna(False)]
            if rule.endswith('mixed'): g=g[g.mixed.fillna(False)]
            cid=f'{pattern}|{method}|{side}|{rule}|{b}'
            g=g.assign(configuration_id=cid)
            ordered=g.sort_values(['entry_at','signal_at','formation_id','method'],kind='stable').drop_duplicates(['entry_at','side'])
            executed,_=enforce(ordered) if len(ordered) else (ordered,None)
            kind='Control' if rule=='none' else 'Previous' if (rule,b) in originals else 'Fusion'
            row=dict(configuration_id=cid,pattern=pattern,method=method,side=side,rule=rule,buffer_atr=b,kind=kind,**stats(executed))
            rows.append(row); ledgers.append(executed); evaluated.append((row,g))
        prior=max((x for x in evaluated if x[0]['kind']=='Previous'),key=lambda x:x[0]['net_r'])
        eligible=[x for x in evaluated if x[0]['kind']=='Fusion' and x[0]['closed']>=50 and x[0]['profit_factor']>=1.2 and x[0]['net_r']>prior[0]['net_r'] and x[0]['drawdown_r']<=prior[0]['drawdown_r']]
        best=max(eligible,key=lambda x:x[0]['net_r']) if eligible else prior
        configs.append(dict(best[0],previous_net_r=prior[0]['net_r'],decision='Experimental improvement' if eligible else 'Retain previous'))
        if best[0]['net_r']>0: champions.append(best[1].assign(priority=best[0]['net_r']))
    report=pd.DataFrame(rows); chosen=pd.DataFrame(configs)
    report.to_csv(path/'v41_comparison.csv',index=False); chosen.to_csv(path/'v41_selected.csv',index=False)
    pd.concat(ledgers,ignore_index=True).to_csv(path/'v41_trades.csv',index=False)
    st.dataframe(chosen,hide_index=True); st.dataframe(report,hide_index=True)
    if champions:
        pool=pd.concat(champions,ignore_index=True).sort_values(['entry_at','priority','signal_at','configuration_id'],ascending=[True,False,True,True],kind='stable').drop_duplicates(['entry_at','side'])
        combined,audit=enforce(pool)
        pd.DataFrame([stats(combined)]).to_csv(path/'v41_portfolio.csv',index=False)
        combined.to_csv(path/'v41_portfolio_trades.csv',index=False); audit.to_csv(path/'v41_audit.csv',index=False)
        st.write('Combined portfolio',stats(combined))
    st.caption('Exploratory in-sample results only; no automatic validation or production promotion.')
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
        for p in path.glob('v41_*.csv'): z.write(p,p.name)
    st.download_button('Download V4.1 results',buf.getvalue(),'V41_15M.zip')
