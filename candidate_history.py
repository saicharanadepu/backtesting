"""Append-only research registry; never promotes in-sample candidates."""
from pathlib import Path
import hashlib,json
import numpy as np
import pandas as pd

HISTORY=Path.home()/'.btc_backtesting'/'master_research_history'
COMMITS={'V3.5':'203a99355b2c4d4959c88c0c23d8d89aa8ad6e90','V3.0':'1524f850fd8664d184d5b76e013972701ef88095','V3.1':'1524f850fd8664d184d5b76e013972701ef88095','V3.2':'7a6bd9f675b7cff92e7953970536cbb0a09b2ce0','V3.3':'cf870b1d7a9d0b97a305687b14250439aa51bc4b','V3.4':'3f6b00b997fa00dbc60755f99ceaea64a77981dd','Adaptive MTF V2':'df010d200279b4c868b49377daa60d6084cc9f6f'}

def enrich(d):
    d=d.copy()
    n=pd.to_numeric(d.closed,errors='coerce')
    w=pd.to_numeric(d.wins,errors='coerce')
    p=w/n.where(n>0)
    z=1.95996398454
    center=(p+z*z/(2*n))/(1+z*z/n)
    half=z*np.sqrt(p*(1-p)/n+z*z/(4*n*n))/(1+z*z/n)
    d['win_rate_95_lower_pct']=100*(center-half).clip(0,1)
    d['win_rate_95_upper_pct']=100*(center+half).clip(0,1)
    d['expectancy_r']=d.net_r/n.where(n>0)
    d['qualification']=np.select([(d.net_r>0)&(n>=100)&(d.profit_factor>=1.5),(d.net_r>0)&(n>=50)&(d.profit_factor>=1.2),(d.net_r>0)&(n>=10),d.net_r>0],['Strong candidate','Promising','Early candidate','Small sample positive'],default='Not profitable')
    d['validation']='In-sample only'
    d['source_commit']=d.version.astype(str).map(lambda v: next((c for k,c in COMMITS.items() if v.startswith(k)),None))
    return d

def import_history(root):
    # Import exact historical comparison reports, not arbitrary similarly named summaries.
    names={'mtf_confirmation_comparison_15M.csv','v31_comparison_15M.csv','v32_comparison_15M.csv','v33_comparison_15M.csv','v34_comparison_15M.csv','v35_comparison_15M.csv','v36_comparison_15M.csv','v37_comparison_15M.csv'}
    dest=HISTORY/'imports'; dest.mkdir(parents=True,exist_ok=True)
    for p in Path(root).rglob('*.csv'):
        if p.name not in names and p.name not in ('BTC_historical_configuration_registry.csv','BTC_registry_through_V34.csv','BTC_registry_through_V35.csv'): continue
        raw=p.read_bytes(); key=hashlib.sha256(raw).hexdigest()
        target=dest/(key+'.csv')
        if target.exists(): continue
        d=pd.read_csv(p)
        if not {'version','pattern','method','closed','wins','net_r','profit_factor'}.issubset(d.columns): continue
        d=d[d.pattern.notna()].copy()
        d['source']=p.name
        if 'timeframe' not in d: d['timeframe']='15M'
        d['scope_status']='Imported; date range and dataset fingerprint not independently verified'
        enrich(d).to_csv(target,index=False)

def record_and_show(report,dest,tf,start,end,digest):
    import streamlit as st
    d=report[report.pattern.notna()].copy()
    d['timeframe']=tf; d['start']=start; d['end']=end; d['dataset_hash']=digest
    d['scope_status']='Recorded run'
    d=enrich(d)
    d.to_csv(dest/'configurations.csv',index=False)
    st.caption('Research saved. Open Candidate Intelligence to review all versions.')

def render():
    import streamlit as st
    st.subheader('Historical candidate intelligence')
    if st.checkbox('Import historical comparison CSVs from local reports',value=True,key='candidate_import'):
        import_history(Path.home()/'.btc_backtesting'/'geometry_reports')
        import_history(Path(__file__).resolve().parent/'historical_reports')
    frames=[pd.read_csv(p) for p in HISTORY.glob('*/configurations.csv')]
    frames += [pd.read_csv(p) for p in (HISTORY/'imports').glob('*.csv')]
    if not frames:
        st.info('Run research or place historical CSV files in historical_reports.')
        return
    all_rows=pd.concat(frames,ignore_index=True).drop_duplicates()
    cols=st.columns(3)
    cols[0].metric('Recorded observations',len(all_rows))
    cols[1].metric('Positive observations',int((all_rows.net_r>0).sum()))
    cols[2].metric('Independently validated',0)
    for field in ('version','pattern','side','timeframe','regime'):
        if field not in all_rows: continue
        values=sorted(all_rows[field].dropna().astype(str).unique())
        chosen=st.multiselect(field.title(),values,key='candidate_filter_'+field)
        if chosen: all_rows=all_rows[all_rows[field].astype(str).isin(chosen)]
    st.bar_chart(all_rows.groupby('version').net_r.count())
    # Keep all runs; never merge distinct date scopes based on performance.
    candidates=all_rows[all_rows.qualification.isin(['Early candidate','Promising','Strong candidate'])].sort_values(['expectancy_r','closed'],ascending=False)
    st.caption('Historical observations, not validated probabilities. Repeated imports or overlapping scopes are not independent evidence.')
    st.write(f'{len(all_rows)} recorded rows; {len(candidates)} candidate observations')
    st.metric('Shortlisted observations',len(candidates))
    st.dataframe(candidates,hide_index=True)
    with st.expander('All observations including rejected'):
        st.dataframe(all_rows,hide_index=True)
    modules=Path(__file__).resolve().parent/'research_versions'
    with st.expander('Preserved version code'):
        for p in sorted(modules.glob('*.py')):
            st.download_button(p.name,p.read_bytes(),p.name,key='source_'+p.name)
    st.download_button('Download all historical configurations',all_rows.to_csv(index=False),'BTC_historical_configuration_registry.csv',key='all_history')
    st.download_button('Download candidate shortlist',candidates.to_csv(index=False),'BTC_candidate_shortlist.csv',key='candidate_history')
    st.download_button('Download candidate configuration metadata',candidates.to_json(orient='records',indent=2),'BTC_candidate_metadata.json',key='candidate_json')
