"""V6.2: cross-pattern screening plus frozen historical replay."""
from pathlib import Path
import pandas as pd
import numpy as np
from research_versions import v61_multi,v40_multi

def read(p):
    try: return pd.read_csv(p)
    except (FileNotFoundError,pd.errors.EmptyDataError): return pd.DataFrame()

def run(frame,found,step,start,end,tf,report_dir,check_cancel):
    import streamlit as st
    path=Path(report_dir); path.mkdir(parents=True,exist_ok=True)
    adaptive=path/'adaptive'; adaptive.mkdir(exist_ok=True)
    historical=path/'historical'; historical.mkdir(exist_ok=True)
    st.subheader('Group A — historical frozen candidates')
    previous=st.session_state.get('v40_candidate_group','All Shortlisted')
    st.session_state['v40_candidate_group']='All Shortlisted'
    try:
        v40_multi.run(frame,found,step,start,end,tf,historical,check_cancel)
    finally:
        st.session_state['v40_candidate_group']=previous
    check_cancel()
    st.subheader('Groups B/C — original and adaptive screening')
    v61_multi.run(frame,found,step,start,end,tf,adaptive,check_cancel)
    d=read(adaptive/'v61_comparison.csv')
    selected=read(adaptive/'v61_selected.csv')
    old=read(historical/'v40_individual.csv')
    if not old.empty:
        old['timeframe']=tf
        old['side']=old.side.astype(str).replace({'1':'BUY','1.0':'BUY','-1':'SELL','-1.0':'SELL'})
        old['stage']='historical replay'
        old['expectancy']=old.net_r/old.closed.replace(0,np.nan)
        old['decision']=np.select([(old.closed>=100)&(old.net_r>0)&(old.profit_factor>=1.5),(old.closed>=50)&(old.net_r>0)&(old.profit_factor>=1.2)],['Strong replay candidate','Promising replay candidate'],default='Not qualified')
        old.to_csv(path/'v62_historical_comparison.csv',index=False)
        st.dataframe(old.sort_values('net_r',ascending=False),hide_index=True)
    if not d.empty:
        d['version']='V6.1'
        d['expectancy']=d.net_r/d.closed.replace(0,np.nan)
        d['research_group']=np.where(d.rule.str.startswith('quality')|d.method.str.startswith('Delayed'),'Adaptive','Original detector / common rules')
        d.to_csv(path/'v62_all_comparison.csv',index=False)
        # Rank only validation observations; never use holdout to select the next candidate.
        q=d[(d.stage=='validation')&(d.closed>=20)&(d.net_r>0)&(d.profit_factor>=1.2)].copy()
        q=q.sort_values(['expectancy','net_r','closed'],ascending=False).drop_duplicates(['pattern','side'])
        top=q.groupby('side',sort=False).head(5)
        top.to_csv(path/'v62_best_validation.csv',index=False)
        st.subheader('Top five distinct patterns per direction — validation only')
        st.dataframe(top,hide_index=True)
        if not selected.empty:
            selected.to_csv(path/'v62_selected.csv',index=False)
    # Historical and adaptive periods differ: never pool into one performance ranking.
    st.caption('Historical replay and adaptive validation are separate rankings. Exact replay currently supports registered V3.1–V3.9 sources on their original timeframe. Other historical versions require explicit replay adapters.')
    for name in ('v62_best_validation.csv','v62_selected.csv','v62_historical_comparison.csv'):
        f=path/name
        if f.exists(): st.download_button('Download '+name,f.read_bytes(),name,key=str(f))

def leaderboard(root):
    import streamlit as st
    root=Path(root)
    for filename,label in [('v62_best_validation.csv','Adaptive validation leaderboard'),('v62_historical_comparison.csv','Historical replay leaderboard'),('v62_selected.csv','Holdout outcomes / screening decisions')]:
        frames=[read(p) for p in root.glob('*/v62/'+filename)]
        frames=[x for x in frames if not x.empty]
        if not frames: continue
        d=pd.concat(frames,ignore_index=True)
        if filename=='v62_historical_comparison.csv':
            d=d[d.decision.isin(['Strong replay candidate','Promising replay candidate'])].sort_values(['expectancy','net_r'],ascending=False).drop_duplicates(['timeframe','side','pattern']).groupby(['timeframe','side']).head(5)
        st.subheader(label); st.dataframe(d,hide_index=True)
        st.download_button('Download '+label,d.to_csv(index=False),filename,key='combined_'+filename)
        d.to_csv(root/filename,index=False)
