"""Append-only research registry; never promotes in-sample candidates."""
from pathlib import Path
import hashlib,json
import numpy as np
import pandas as pd

HISTORY=Path.home()/'.btc_intelligence_v1'/'master_research_history'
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
    names={'mtf_confirmation_comparison_15M.csv','v31_comparison_15M.csv','v32_comparison_15M.csv','v33_comparison_15M.csv','v34_comparison_15M.csv','v35_comparison_15M.csv','v36_comparison_15M.csv','v37_comparison_15M.csv','v38_comparison_15M.csv','v39_comparison_15M.csv'}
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
    st.subheader('Candidate Intelligence')
    if st.button('Refresh historical reports'):
        import_history(Path.home()/'.btc_intelligence_v1'/'geometry_reports')
        import_history(Path(__file__).resolve().parent/'historical_reports')
    frames=[pd.read_csv(p) for p in HISTORY.glob('*/configurations.csv')]
    frames += [pd.read_csv(p) for p in (HISTORY/'imports').glob('*.csv')]
    if not frames:
        st.info('Run research or refresh historical reports.')
        return
    raw=pd.concat(frames,ignore_index=True).drop_duplicates()
    d=raw.copy()
    for field in ('version','pattern','method','side','timeframe','regime','scope','dataset_hash','start','end'):
        if field not in d: d[field]=None
    d['Direction']=d.side.astype(str).replace({'1':'BUY','1.0':'BUY','-1':'SELL','-1.0':'SELL'})
    d['Version']=d.version.astype(str).str.extract(r'^(V3\\.\\d+|V2)',expand=False).fillna('Legacy / unclassified')
    d['Timeframe']=d.timeframe.fillna('Unknown')
    d['Market']=d.regime.fillna('Not classified')
    d['Period']=d.start.fillna('Unknown').astype(str)+' — '+d.end.fillna('Unknown').astype(str)
    # Collapse identical displayed observations only when data scope is known.
    known=d.dataset_hash.notna() & d.start.notna() & d.end.notna()
    keys=['version','pattern','method','Direction','Timeframe','Market','scope','dataset_hash','start','end','closed','wins','net_r','profit_factor']
    d=pd.concat([d[known].drop_duplicates(keys),d[~known]],ignore_index=True)
    qualified=['Early candidate','Promising','Strong candidate']
    d['Candidate']=d.qualification.isin(qualified)
    st.caption('Research observations, not validated strategies. Unknown scopes and repeated tests may overlap.')
    cols=st.columns(4)
    cols[0].metric('Versions',d.Version.nunique())
    cols[1].metric('Positive observations',int((d.net_r>0).sum()))
    cols[2].metric('Shortlisted',int(d.Candidate.sum()))
    cols[3].metric('Validated',0)
    overview,individual,notes,export=st.tabs(['Version overview','Individual pattern','Implementation notes','Research export'])
    with notes:
        from version_implementation_notes import render as render_notes
        render_notes()
    def readable(g):
        cols=['version','pattern','method','Direction','Timeframe','Market','closed','wins','losses','win_pct','net_r','profit_factor','expectancy_r','qualification','Period']
        names={'version':'Experiment','pattern':'Pattern','method':'Entry','closed':'Trades','wins':'Wins','losses':'Losses','win_pct':'Win %','net_r':'Net R','profit_factor':'PF','expectancy_r':'R / trade','qualification':'Status'}
        return g.reindex(columns=cols).rename(columns=names).round(2)
    with overview:
        summary=d.groupby('Version').agg(Observations=('version','size'),Positive=('net_r',lambda x:int((x>0).sum())),Shortlisted=('Candidate','sum'),Promising=('qualification',lambda x:int(x.isin(['Promising','Strong candidate']).sum()))).reset_index()
        st.dataframe(summary,hide_index=True,use_container_width=True)
        st.bar_chart(summary.set_index('Version')[['Shortlisted','Promising']])
        version=st.selectbox('Review version',['All']+sorted(d.Version.unique()),key='clean_version')
        g=d if version=='All' else d[d.Version.eq(version)]
        st.markdown('**Top candidate observations**')
        st.dataframe(readable(g[g.Candidate].sort_values(['net_r','closed'],ascending=False).head(15)),hide_index=True,use_container_width=True)
        st.caption('Ranked by observed net R, not by expected future returns. Different periods and scopes are not directly comparable.')
    with individual:
        a,b,c=st.columns(3)
        pattern=a.selectbox('Pattern',sorted(d.pattern.dropna().astype(str).unique()),key='clean_pattern')
        tf=b.selectbox('Timeframe',['All']+sorted(d.Timeframe.unique()),key='clean_tf')
        side=c.selectbox('Direction',['Both','BUY','SELL'],key='clean_side')
        g=d[d.pattern.eq(pattern)]
        if tf!='All': g=g[g.Timeframe.eq(tf)]
        if side!='Both': g=g[g.Direction.eq(side)]
        v=st.selectbox('Version',['All']+sorted(g.Version.unique()),key='clean_individual_version')
        if v!='All': g=g[g.Version.eq(v)]
        only=st.checkbox('Show shortlisted only',value=True,key='clean_shortlist')
        if only: g=g[g.Candidate]
        g=g.sort_values(['net_r','closed'],ascending=False)
        if g.empty: st.info('No matching observations. Disable shortlisted-only to see unsuccessful tests.')
        else:
            best=g.iloc[0]
            st.markdown('**Highest observed net R in selection**')
            a,b,c,e=st.columns(4)
            a.metric('Net R',round(best.net_r,2))
            b.metric('Trades',int(best.closed))
            c.metric('Win rate',f'{100*best.wins/best.closed:.2f}%' if best.closed else 'N/A')
            e.metric('Profit factor',round(best.profit_factor,2))
            st.caption(str(best.version)+' | '+str(best.method)+' | '+str(best.Direction)+' | '+str(best.Period))
            st.dataframe(readable(g),hide_index=True,use_container_width=True)
    with export:
        import io,zipfile
        candidates=raw[raw.qualification.isin(qualified)]
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
            z.writestr('all_observations.csv',raw.to_csv(index=False))
            z.writestr('candidate_shortlist.csv',candidates.to_csv(index=False))
            z.writestr('version_summary.csv',summary.to_csv(index=False))
            from version_implementation_notes import NOTES
            z.writestr('version_implementation_notes.csv',pd.DataFrame(NOTES,columns=['Version','Research','Implementation','Purpose / limitations']).to_csv(index=False))
            for p in HISTORY.glob('*/scope.json'):
                z.write(p,'scopes/'+p.parent.name+'.json')
        st.download_button('Download consolidated research ZIP',buf.getvalue(),'BTC_candidate_review.zip',mime='application/zip')
        st.download_button('Download full registry CSV',raw.to_csv(index=False),'BTC_historical_configuration_registry.csv')
        with st.expander('Preserved source modules'):
            for p in sorted((Path(__file__).resolve().parent/'research_versions').glob('*.py')):
                st.download_button(p.name,p.read_bytes(),p.name,key='source_'+p.name)
