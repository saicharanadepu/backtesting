"""V4.0 frozen shortlist replay, independent and combined."""
import hashlib,importlib,json
from pathlib import Path
import pandas as pd
from candidate_history import HISTORY,enrich
from research_versions.v39_multi import stats
from trade_execution_policy import enforce

def select_candidates(tf,step,group='Strong Candidates',transfer=False):
    groups={'Strong Candidates':['Strong candidate'],'Promising Candidates':['Promising'],'Early Candidates':['Early candidate'],'All Shortlisted':['Strong candidate','Promising','Early candidate']}
    from research_version_runner import supported
    root=Path(__file__).resolve().parent
    rows=[]
    for p in HISTORY.glob('*/configurations.csv'):
        d=pd.read_csv(p)
        if not {'source_module','source_hash','start','end','timeframe','version','pattern','method','side','closed','wins','net_r','profit_factor'}.issubset(d): continue
        d=d[(d.start==1593475200)&(d.end==1640995200)]
        if not transfer: d=d[d.timeframe==tf]
        rows.append(d)
    if not rows:
        return pd.DataFrame(),pd.DataFrame()
    d=enrich(pd.concat(rows,ignore_index=True))
    d=d[d.qualification.isin(groups[group])].copy()
    d['side']=pd.to_numeric(d.side,errors='coerce')
    d=d[d.side.isin([1,-1])]
    keys=['source_module','source_hash','version','pattern','method','side','regime']
    if 'regime' not in d: d['regime']=''
    d['regime']=d.regime.fillna('')
    d=d.sort_values(['net_r','closed'],ascending=False).drop_duplicates(keys)
    # Freeze the selection before examining replay outcomes.
    accepted=[]; blocked=[]
    for r in d.to_dict('records'):
        name=str(r['source_module']).replace('_multi.py','')
        src=root/(name+'_multi.py')
        if name not in ['v31','v32','v33','v34','v35','v36','v37','v38','v39'] or not src.exists() or hashlib.sha256(src.read_bytes()).hexdigest()!=r['source_hash']:
            blocked.append(dict(r,reason='Unsupported or changed source module')); continue
        label='V3.0 / V3.1' if name=='v31' else 'V3.'+name[2:]
        if not supported(label,step):
            blocked.append(dict(r,reason='Incompatible timeframe')); continue
        if transfer and ((name=='v39' and '4H mixed' in str(r['version']) and (step>14400 or 14400%step))):
            blocked.append(dict(r,reason='Required 4H context unavailable')); continue
        r['candidate_id']=hashlib.sha256(json.dumps([str(r[k]) for k in keys]+[tf]).encode()).hexdigest()
        accepted.append(r)
    return pd.DataFrame(accepted),pd.DataFrame(blocked)

def run(frame,found,step,start,end,tf,report_dir,check_cancel,candidate_group=None,transfer=False):
    import streamlit as st
    path=Path(report_dir); path.mkdir(parents=True,exist_ok=True)
    group=candidate_group or st.session_state.get('v40_candidate_group','Strong Candidates')
    selected,blocked=select_candidates(tf,step,group,transfer=transfer)
    blocked.to_csv(path/'v40_blocked.csv',index=False)
    if selected.empty:
        st.warning('No executable candidates in selected group. No fallback to all patterns.')
        return
    found=found[found.pattern.isin(selected.pattern)].reset_index(drop=True)
    if found.empty:
        st.warning('No selected candidate patterns detected in this period.')
        return
    selected.to_csv(path/'v40_frozen_candidates.csv',index=False)
    st.dataframe(selected[['version','pattern','method','side','closed','win_pct','net_r','qualification']],hide_index=True)
    summaries=[]; ledgers=[]; pools=[]; seen=set()
    for source,group in selected.groupby('source_module',sort=True):
        check_cancel()
        name=source.replace('_multi.py','')
        mod=importlib.import_module('research_versions.'+name+'_replay')
        for version,raw in mod.replay(frame,found,step,start,end,tf,path,check_cancel):
            for r in group[group.version.eq(version)].to_dict('records'):
                check_cancel()
                cid=r['candidate_id']; seen.add(cid)
                g=raw[(raw.pattern==r['pattern'])&(raw.method==r['method'])&(raw.side==r['side'])].copy()
                if r['regime']:
                    if 'regime' not in g: raise ValueError('Missing source regime')
                    g=g[g.regime.eq(r['regime'])]
                g['candidate_id']=cid; g['source_version']=version
                g['priority']=float(r['net_r'])
                pools.append(g)
                ordered=g.sort_values(['entry_at','signal_at','formation_id','method'],kind='stable').drop_duplicates(['entry_at','side'])
                executed,audit=enforce(ordered)
                ledgers.append(executed)
                summaries.append(dict(candidate_id=cid,version=version,pattern=r['pattern'],method=r['method'],side=r['side'],regime=r['regime'],qualification=r['qualification'],origin_timeframe=r['timeframe'],target_timeframe=tf,transfer_mode='bar-count preserved' if transfer else 'original',reference_net_r=r['net_r'],reference_win_pct=r['win_pct'],**stats(executed)))
    missing=selected[~selected.candidate_id.isin(seen)]
    missing.to_csv(path/'v40_unmatched.csv',index=False)
    if not summaries:
        st.warning('No matching experiment labels.'); return
    report=pd.DataFrame(summaries)
    pool=pd.concat(pools,ignore_index=True)
    # Priority is frozen training net R, not replay outcome.
    ordered=pool.sort_values(['entry_at','priority','signal_at','candidate_id'],ascending=[True,False,True,True],kind='stable')
    combined,audit=enforce(ordered.drop_duplicates(['entry_at','side']))
    portfolio=pd.DataFrame([dict(side=s,**stats(combined if s=='ALL' else combined[combined.side==s])) for s in ['ALL',1,-1]])
    report.to_csv(path/'v40_individual.csv',index=False)
    portfolio.to_csv(path/'v40_portfolio.csv',index=False)
    pd.concat(ledgers,ignore_index=True).to_csv(path/'v40_individual_trades.csv',index=False)
    combined.to_csv(path/'v40_portfolio_trades.csv',index=False)
    audit.to_csv(path/'v40_portfolio_audit.csv',index=False)
    st.subheader('Combined portfolio'); st.dataframe(portfolio,hide_index=True)
    st.subheader('Individual candidates'); st.dataframe(report,hide_index=True)
    st.caption('Reference metrics are portfolio-conditioned observations, not standalone controls. Replay is not automatically out-of-sample validation.')
    if len(missing): st.warning(f'{len(missing)} candidates had unmatched experiment labels.')
    import io,zipfile
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
        for p in path.glob('v40_*.csv'): z.write(p,p.name)
    st.download_button('Download V4.0 results',buf.getvalue(),f'V40_{tf}.zip',key='v40_'+tf)
