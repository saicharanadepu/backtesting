"""V6.6: cross-pattern screening plus frozen historical replay."""
from pathlib import Path
import pandas as pd
import numpy as np
from research_versions import v66_adaptive,v40_multi

def read(p):
    try: return pd.read_csv(p)
    except (FileNotFoundError,pd.errors.EmptyDataError): return pd.DataFrame()

def run(frame,found,step,start,end,tf,report_dir,check_cancel):
    import streamlit as st
    path=Path(report_dir); path.mkdir(parents=True,exist_ok=True)
    adaptive=path/'adaptive'; adaptive.mkdir(exist_ok=True)
    historical=path/'historical'; historical.mkdir(exist_ok=True)
    st.subheader('Group A — historical frozen candidates')
    v40_multi.run(frame,found,step,start,end,tf,historical,check_cancel,candidate_group='All Shortlisted',transfer=True)
    check_cancel()
    st.subheader('Groups B/C — original and adaptive screening')
    v66_adaptive.run(frame,found,step,start,end,tf,adaptive,check_cancel)
    d=read(adaptive/'v66_comparison.csv')
    selected=read(adaptive/'v66_selected.csv')
    if not selected.empty:
        selected.groupby(['timeframe','decision']).size().rename('count').reset_index().to_csv(path/'v66_qualification_comparison.csv',index=False)
    coverage=read(adaptive/'v66_coverage_comparison.csv')
    if not coverage.empty: coverage.to_csv(path/'v66_coverage_comparison.csv',index=False)
    old=read(historical/'v40_individual.csv')
    if not old.empty:
        old['timeframe']=tf
        old['side']=old.side.astype(str).replace({'1':'BUY','1.0':'BUY','-1':'SELL','-1.0':'SELL'})
        old['stage']='historical replay'
        old['expectancy']=old.net_r/old.closed.replace(0,np.nan)
        old['decision']=np.select([(old.closed>=100)&(old.net_r>0)&(old.profit_factor>=1.5),(old.closed>=50)&(old.net_r>0)&(old.profit_factor>=1.2)],['Strong replay candidate','Promising replay candidate'],default='Not qualified')
        old.loc[old.closed<10,'decision']='Insufficient sample'
        old.loc[(old.closed>=10)&(old.net_r>0)&old.decision.eq('Not qualified'),'decision']='Early candidate'
        old.to_csv(path/'v66_historical_comparison.csv',index=False)
        st.dataframe(old.sort_values('net_r',ascending=False),hide_index=True)
    if not d.empty:
        d['version']='V6.6'
        d['expectancy']=d.net_r/d.closed.replace(0,np.nan)
        d['research_group']=np.where(d.rule.str.startswith('quality')|d.method.str.startswith('Delayed'),'Adaptive','Original detector / common rules')
        d.to_csv(path/'v66_all_comparison.csv',index=False)
        # Rank only validation observations; never use holdout to select the next candidate.
        q=d[(d.stage=='validation')&(d.closed>=20)&(d.net_r>0)&(d.profit_factor>=1.2)].copy()
        q=q.sort_values(['expectancy','net_r','closed'],ascending=False).drop_duplicates(['pattern','side'])
        top=q.groupby('side',sort=False).head(5)
        top.to_csv(path/'v66_best_validation.csv',index=False)
        st.subheader('Top five distinct patterns per direction — validation only')
        st.dataframe(top,hide_index=True)
        if not selected.empty:
            selected.to_csv(path/'v66_selected.csv',index=False)
    retained=[]
    if not old.empty:
        h=old[(old.closed>=10)&(old.net_r>0)&(old.profit_factor>=1.2)].copy()
        h['source']='historical replay'
        retained.append(h)
    if not d.empty:
        t=d[(d.stage=='training')&(d.closed>=10)&(d.net_r>0)&(d.profit_factor>=1.2)].copy()
        t=t.sort_values(['net_r','closed'],ascending=False).drop_duplicates(['pattern','side','trade_signature'])
        t['source']='adaptive training'
        retained.append(t)
    if retained:
        registry=pd.concat(retained,ignore_index=True)
        registry['research_status']='Retained for research only'
        registry.to_csv(path/'v66_candidates.csv',index=False)
        st.subheader('Preserved research candidates — separate source periods')
        st.dataframe(registry,hide_index=True)
        st.download_button('Download preserved candidates',registry.to_csv(index=False),'v66_candidates.csv',key=str(path/'registry'))
    # Historical and adaptive periods differ: never pool into one performance ranking.
    st.caption('Historical replay and adaptive validation are separate rankings. Exact replay currently supports registered V3.1–V3.9 sources across compatible timeframes with original candle-count parameters. Other historical versions require explicit replay adapters.')
    for name in ('v66_best_validation.csv','v66_selected.csv','v66_historical_comparison.csv'):
        f=path/name
        if f.exists(): st.download_button('Download '+name,f.read_bytes(),name,key=str(f))

def leaderboard(root):
    import streamlit as st
    root=Path(root)
    for filename,label in [('v66_best_validation.csv','Adaptive validation leaderboard'),('v66_historical_comparison.csv','Historical replay leaderboard'),('v66_selected.csv','Holdout outcomes / screening decisions')]:
        frames=[read(p) for p in root.glob('*/v66/'+filename)]
        frames=[x for x in frames if not x.empty]
        if not frames: continue
        d=pd.concat(frames,ignore_index=True)
        if filename=='v66_historical_comparison.csv':
            matrix=d.pivot_table(index=['pattern','side','version','method'],columns='timeframe',values='net_r',aggfunc='max')
            st.subheader('Historical transfer matrix — best observed net R per cell (screening only)')
            st.dataframe(matrix)
            st.download_button('Download transfer matrix',matrix.to_csv(),'v66_transfer_matrix.csv',key='v66_matrix')
            matrix.to_csv(root/'v66_transfer_matrix.csv')
            d=d[d.decision.isin(['Strong replay candidate','Promising replay candidate'])].sort_values(['expectancy','net_r'],ascending=False).drop_duplicates(['timeframe','side','pattern']).groupby(['timeframe','side']).head(5)
        st.subheader(label); st.dataframe(d,hide_index=True)
        st.download_button('Download '+label,d.to_csv(index=False),filename,key='combined_'+filename)
        d.to_csv(root/filename,index=False)
