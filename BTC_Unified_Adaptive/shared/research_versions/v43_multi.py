"""V4.3 exploratory fusion of positive V4.0 replay concepts."""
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
    indexed=found[found.pattern.eq('Ascending Channel')].reset_index(drop=True).copy()
    if indexed.empty: return
    names=indexed.pattern.to_dict(); indexed['pattern']=indexed.index.astype(str)
    o,h,l,c=[frame[k].astype(float) for k in ('open','high','low','close')]
    atr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1).rolling(14).mean()
    f=pd.DataFrame({'signal_at':frame.timestamp,'momentum':c-c.shift(3)>=.5*atr,'displacement':(c-o>=.7*atr)&(c>c.shift())})
    ctx=context(frame,step,14400)
    ctx['mixed']=ctx.swing_structure.eq('MIXED') & ~ctx.recent_event.astype(str).str.contains('CHOCH',case=False,na=False)
    trials=[('Control',False,float('inf'),80,2.) ,('Nearest pivot',True,float('inf'),80,2.)]
    trials += [(f'Risk cap {cap} ATR',False,cap,80,2.) for cap in (4,6,8,10,12)]
    trials += [(f'Horizon {n}',False,float('inf'),n,2.) for n in (20,40,60,120,160)]
    trials += [(f'Target {rr}R',False,float('inf'),80,rr) for rr in (1.,1.5,2.5,3.)]
    rows=[]; ledgers=[]; progress=st.progress(0.)
    for i,(label,nearest,cap,horizon,rr) in enumerate(trials):
        check_cancel()
        q=simulate_entries(frame,indexed,buffer=.25,nearest=nearest,max_risk=cap,horizon=horizon,rr=rr).merge(f,on='signal_at',how='left',validate='many_to_one')
        q['formation_id']=q.pattern.astype(int); q['pattern']=q.formation_id.map(names)
        q=q[(q.signal_at>=start)&(q.entry_at<end)&(q.method=='Breakout')&(q.side==1)&q.momentum.fillna(False)&q.displacement.fillna(False)].copy()
        q.loc[q.exit_at>=end,'status']='CENSORED'; q.loc[q.status.eq('CENSORED'),'net_r']=np.nan
        q['known_at']=q.signal_at+step
        q=pd.merge_asof(q.sort_values('known_at'),ctx[['available','mixed']].sort_values('available'),left_on='known_at',right_on='available',direction='backward',tolerance=14399)
        q=q[q.mixed.fillna(False)].sort_values(['entry_at','signal_at','formation_id','method'],kind='stable').drop_duplicates(['entry_at','side'])
        executed,audit=enforce(q) if len(q) else (q,pd.DataFrame())
        row=dict(experiment=label,nearest=nearest,max_risk_atr=cap,horizon=horizon,rr=rr,**stats(executed))
        row['median_risk_atr']=executed.risk_atr.median()
        for status in ('SL','TP','TIMEOUT','CENSORED'):
            row[status]=int(executed.status.eq(status).sum())
        rows.append(row); ledgers.append(executed.assign(experiment=label))
        audit.to_csv(path/f'v43_audit_{i}.csv',index=False)
        progress.progress((i+1)/len(trials))
    report=pd.DataFrame(rows); control=report.iloc[0]
    report['delta_net_r']=report.net_r-control.net_r
    report['delta_pf']=report.profit_factor-control.profit_factor
    report['decision']=np.where((report.closed>=50)&(report.profit_factor>=1.2)&(report.net_r>control.net_r)&(report.drawdown_r<=control.drawdown_r),'Candidate improvement','Retain control / review')
    report.loc[0,'decision']='Control'
    report.to_csv(path/'v43_comparison.csv',index=False)
    ledger=pd.concat(ledgers,ignore_index=True); ledger.to_csv(path/'v43_trades.csv',index=False)
    ledger.groupby(['experiment','status']).net_r.agg(['count','sum','mean']).to_csv(path/'v43_exit_diagnostics.csv')
    ledger['year']=pd.to_datetime(ledger.entry_at,unit='s',utc=True).dt.year
    ledger.groupby(['experiment','year']).net_r.agg(['count','sum','mean']).to_csv(path/'v43_yearly.csv')
    st.dataframe(report,hide_index=True)
    st.caption('One factor at a time; no trailing stops or combined optimization yet. In-sample only.')
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
        for p in path.glob('v43_*.csv'): z.write(p,p.name)
    st.download_button('Download V4.3 results',buf.getvalue(),'V43_15M.zip')
