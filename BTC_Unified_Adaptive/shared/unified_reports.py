"""Evidence-based evaluation; no fabricated AI findings or trade approval."""
from pathlib import Path
import json
import pandas as pd

def read(p):
    try: return pd.read_csv(p)
    except (OSError,pd.errors.EmptyDataError): return pd.DataFrame()

def evaluate_stage(path,stage,label,files):
    result={'stage':stage,'label':label,'tables':[],'findings':[]}
    for p in files:
        d=read(p); item={'file':p.name,'rows':len(d)}
        if 'net_r' in d:
            n=pd.to_numeric(d.net_r,errors='coerce'); item['positive_rows']=int(n.gt(0).sum()); item['negative_rows']=int(n.lt(0).sum())
            item['top_rows']=json.loads(d.loc[n.dropna().nlargest(3).index].to_json(orient='records'))
        result['tables'].append(item)
    result['findings'].append('Evidence available; configuration rows are not independent trades.' if any(x['rows'] for x in result['tables']) else 'Insufficient evidence; no performance conclusion.')
    result['next_experiment']={1:'Inspect baseline trade evidence and execution exclusions.',21:'Inspect candidate rejection counts; extend training data if samples are too small.',26:'Review training and validation eligibility before interpreting coverage.',28:'Check model sample size and calibration coverage.',32:'Evaluate frozen candidates on independent chronological data.',35:'Inspect overlap and portfolio drawdown; no live approval.'}.get(stage,'Review stage evidence.')
    p=path/f'AI_stage_{stage}.json'; p.write_text(json.dumps(result,indent=2)); return p

def evaluate(path):
    d=read(path/'discovery_comparison.csv'); out={'engine':'V1.0','evaluation_type':'statistical evidence, not LLM','stages':[],'confirmation_comparison':[]}
    for p in sorted(path.glob('AI_stage_*.json'),key=lambda p:int(p.stem.split('_')[-1])): out['stages'].append(json.loads(p.read_text()))
    if not d.empty and {'fold','rule','pattern','side','method','net_r','closed'}.issubset(d):
        t=d[d.fold=='train']; keys=['pattern','side','method']; b=t[t.rule=='baseline'][keys+['net_r','closed']].rename(columns={'net_r':'baseline_net_r','closed':'baseline_closed'}); c=t[t.rule!='baseline'].merge(b,on=keys); c['delta_net_r']=c.net_r-c.baseline_net_r
        c.to_csv(path/'confirmation_effectiveness.csv',index=False)
        out['confirmation_comparison']=json.loads(c.nlargest(10,'delta_net_r').to_json(orient='records'))
    b=read(path/'baseline_summary.csv'); decisions=read(path/'candidate_decisions.csv'); bt=read(path/'baseline_trades.csv')
    out['baselines']=json.loads(b.to_json(orient='records'))
    out['candidate_decisions']=decisions.reason.value_counts().to_dict() if 'reason' in decisions else {}
    out['baseline_trade_evidence']={'rows':len(bt),'unique_trade_signatures':int(bt.trade_id.nunique()) if 'trade_id' in bt else 0}
    trades=read(path/'portfolio_trades.csv')
    if not trades.empty and 'net_r' in trades:
        trades[trades.net_r.lt(0)].to_csv(path/'portfolio_failed_trades.csv',index=False)
    deep=read(path/'deep_regime_summary.csv'); ev=read(path/'deep_trade_evidence.csv')
    out['deep_research']={'regimes':json.loads(deep.to_json(orient='records')), 'evidence_rows':len(ev), 'note':'MAE/MFE include exit candle extremes; intrabar ordering unknown. Target after stop is diagnostic only.'}
    out['htf_comparison']=json.loads(read(path/'htf_comparison.csv').to_json(orient='records'))
    out['decision']='Research only; independent validation required.'
    (path/'AI_Evaluation.json').write_text(json.dumps(out,indent=2))
    return out

def render_workspace(nav):
    import streamlit as st
    from stage_reports import button
    from datetime import datetime
    root=Path.home()/'.btc_intelligence_v1'/'geometry_reports'/'runs'
    runs=sorted((p for p in root.glob('*/research_scope.json') if json.loads(p.read_text()).get('report_schema') in (2,3)),key=lambda p:p.stat().st_mtime,reverse=True)
    if not runs: st.info('No V1 research results. Start from Setup.'); return
    scopes={p.parent:json.loads(p.read_text()) for p in runs}
    def label(p):
        s=scopes[p]; return f"{s.get('pattern','All patterns')} | {s.get('pattern_version',s.get('versions',['V1.0'])[0])} | {s.get('start','?')} to {s.get('end','?')} | {', '.join(s.get('timeframes',[]))} | {datetime.fromtimestamp((p/'research_scope.json').stat().st_mtime):%Y-%m-%d %H:%M:%S} | {p.name[:8]}"
    run=st.selectbox('Research run',list(scopes),format_func=label,key='dashboard_run'); scope=scopes[run]
    dirs=sorted(run.glob('*/unified')); all_eval=[]
    for folder in dirs:
        p=folder/'AI_Evaluation.json'
        if p.exists(): all_eval.append({'timeframe':folder.parent.name,**json.loads(p.read_text())})
    final=json.dumps({'scope':scope,'evaluations':all_eval},separators=(',',':'))
    (run/'Final_AI_Research_Analysis.json').write_text(final)
    st.download_button('Download final research analysis',final,'Final_AI_Research_Analysis.json','application/json',key='final_dashboard')
    from ai_analysis_export import build
    if st.button('Prepare AI analysis ZIP',key='prepare_ai_zip'):
        st.session_state['ai_export_run']=str(run)
        st.session_state['ai_export_bytes']=build(run)
    if st.session_state.get('ai_export_run')==str(run):
        st.download_button('Download AI Research Analysis Package',st.session_state['ai_export_bytes'],'AI_Research_Analysis_Package.zip','application/zip',key='ai_zip_download')
    if not dirs: st.warning('No completed research reports for this run.'); return
    folder=st.selectbox('Timeframe',dirs,format_func=lambda p:p.parent.name,key='dashboard_tf')
    def table(name,title=None,limit=500):
        p=folder/name; st.subheader(title or p.stem.replace('_',' ').title())
        if not p.exists(): st.info('Report not generated.'); return
        d=read(p)
        if d.empty: st.info('No rows recorded for this report.'); return
        st.caption(f'{len(d):,} rows · showing up to {limit:,}')
        st.dataframe(d.head(limit),hide_index=True,use_container_width=True)
        st.download_button('Download '+p.stem,p.read_bytes(),name,key='csv_'+name)
    if any('Focused' in v for v in scope.get('versions',[])):
        status=folder/'execution_status.json'
        if status.exists(): st.json(json.loads(status.read_text()))
        else: st.warning('No execution status recorded for this older run.')
        if not (folder/'focused_experiments.csv').exists():
            st.error('Focused results missing. Select the latest run or inspect execution failure.'); return
        table('focused_best_exploratory.csv','Focused candidate comparison')
        table('focused_experiments.csv','All focused experiments')
        st.warning('Exploratory results only. Baseline mismatch or insufficient trades prevents promotion.')
        return
    b=read(folder/'baseline_summary.csv'); d=read(folder/'discovery_comparison.csv'); c=read(folder/'candidate_decisions.csv'); selected=read(folder/'selected.csv'); portfolio=read(folder/'portfolio_summary.csv'); bt=read(folder/'baseline_trades.csv')
    st.subheader('Research overview')
    cols=st.columns(4)
    for col,(k,v) in zip(cols,[('Baseline configurations',len(b)),('Discovery result rows',len(d)),('Selected candidates',len(selected)),('Unique baseline trade signatures',bt.trade_id.nunique() if 'trade_id' in bt else None)]): col.metric(k,'Not reported' if v is None else f'{v:,}')
    st.caption('Configuration rows and baseline trade signatures are not portfolio trade counts. Selected candidates passed screening, not necessarily holdout validation.')
    if portfolio.empty: st.warning('No portfolio holdout results. Do not interpret this as zero profit or a validated strategy.')
    else:
        r=portfolio.iloc[0]; cols=st.columns(5)
        for col,(k,field) in zip(cols,[('Holdout closed trades','closed'),('Holdout win %','win_pct'),('Holdout net R','net_r'),('Profit factor','profit_factor'),('Drawdown R','drawdown_r')]):
            v=r.get(field); col.metric(k,'—' if pd.isna(v) else f'{v:,.2f}')
    if nav in ('Results','Baseline Research'):
        st.subheader('Baseline performance by configuration')
        if not b.empty:
            view=b.copy()
            for field,title in [('pattern','Pattern'),('side','Direction'),('method','Entry method'),('fold','Data split')]:
                if field in view:
                    options=list(view[field].dropna().unique()); chosen=st.multiselect(title,options,default=options,key='filter_'+field,format_func=lambda x: {1:'BUY',-1:'SELL'}.get(x,str(x)))
                    view=view[view[field].isin(chosen)]
            if 'side' in view: view['side']=view.side.map({1:'BUY',-1:'SELL'}).fillna(view.side)
            st.dataframe(view,hide_index=True,use_container_width=True)
            if not view.empty and {'pattern','net_r','side','method','fold'}.issubset(view):
                chart=view.assign(configuration=view.pattern.astype(str)+' / '+view.side.astype(str)+' / '+view.method.astype(str)+' / '+view.fold.astype(str)).set_index('configuration')
                st.bar_chart(chart.net_r.head(40)); st.caption('Net R per baseline configuration; first 40 displayed, not combined portfolio returns.')
            st.download_button('Download baseline summary',(folder/'baseline_summary.csv').read_bytes(),'baseline_summary.csv')
        else: st.info('Baseline summary unavailable.')
    if nav in ('Results','AI Evaluation'):
        st.subheader('Candidate screening decisions')
        if 'reason' in c and not c.empty:
            counts=c.reason.value_counts(); st.bar_chart(counts); st.dataframe(counts.rename('Configurations').reset_index(),hide_index=True)
        else: st.info('No candidate decision evidence recorded.')
    if (folder/'progressive_cycle.json').exists():
        st.subheader('Progressive research cycle')
        cycle=json.loads((folder/'progressive_cycle.json').read_text()); st.dataframe(pd.DataFrame(cycle['stages']),hide_index=True)
        st.caption('Previous comparable runs: '+str(len(cycle['previous_comparable_runs'])))
    if nav=='Results':
        table('progressive_comparison.csv')
        table('joint_comparison.csv')
        table('joint_selected.csv')
        table('joint_trade_evidence.csv')
        table('joint_missed_opportunities.csv')
        table('selected.csv','Selected candidates — holdout results')
        table('confirmation_effectiveness.csv','Confirmation vs baseline')
        for n in ['entry_exit_experiments.csv','entry_exit_selected.csv','entry_exit_portfolio.csv','overlap_audit.csv','sample_adequacy.csv']: table(n)
        table('portfolio_trades.csv','Portfolio trade ledger')
        table('regime_summary.csv','Market regime performance')
        table('discovery_comparison.csv','Full discovery results')
    elif nav=='Baseline Research':
        for n in ['baseline_trades.csv','execution_audit.csv','failed_trades.csv','deep_regime_summary.csv','deep_trade_evidence.csv','deep_loss_evidence.csv']: table(n)
    elif nav=='AI Evaluation':
        p=folder/'AI_Evaluation.json'
        if p.exists():
            for stage in json.loads(p.read_text()).get('stages',[]):
                st.subheader(f"Stage {stage['stage']} · {stage['label']}")
                for finding in stage.get('findings',[]): st.write(finding)
                st.write('Next experiment: '+stage.get('next_experiment','Not recorded'))
                st.dataframe(pd.DataFrame([{k:v for k,v in t.items() if k!='top_rows'} for t in stage.get('tables',[])]),hide_index=True)
        else: st.info('AI evaluation not generated.')
        for n in ['confirmation_effectiveness.csv','failed_trades.csv','signal_coverage.csv']: table(n)
    elif nav=='Validation':
        for n in ['selected.csv','probability_calibration.csv','rolling_holdout.csv','bootstrap.csv','portfolio_summary.csv']: table(n)
    else:
        for p in sorted(folder.rglob('stage_status/*.json')): button(p.parent.parent,json.loads(p.read_text()),'report_'+str(p.relative_to(folder)))
        for p in sorted(folder.glob('*.csv')): st.download_button('Download '+p.stem,p.read_bytes(),p.name,key='report_csv_'+p.stem)
