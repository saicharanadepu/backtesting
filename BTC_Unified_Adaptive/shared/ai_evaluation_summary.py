"""Compact copyable research reports; never include individual trades."""
from pathlib import Path
import pandas as pd
import json
from datetime import datetime,timezone

def compact(path,version='',tf='',start=None,end=None,full=False):
    path=Path(path)
    lines=[f'AI EVALUATION | {version} | {tf} | {path.name}']
    if start is not None and end is not None:
        lines.append('UTC scope: '+datetime.fromtimestamp(start,timezone.utc).isoformat()+' to '+datetime.fromtimestamp(end,timezone.utc).isoformat()+' (exclusive)')
    for p in sorted(path.glob('*.csv')):
        name=p.stem.lower()
        if not any(k in name for k in ('comparison','retest_diagnostics','regime_diagnostics','target_diagnostics','yearly','exit_diagnostics','portfolio','selected','best','individual','candidates')) or any(k in name for k in ('trades','evidence')): continue
        try: d=pd.read_csv(p)
        except (pd.errors.EmptyDataError,UnicodeError): continue
        if d.empty: continue
        cols=[k for k in ('configuration_id','candidate_id','baseline_id','raw_signals','filter_rejected','duplicate_rejected','execution_rejected','baseline_wins','baseline_losses','baseline_wins_retained','baseline_losses_retained','baseline_closed','candidate_closed','baseline_win_rate','candidate_win_rate','baseline_net_r','candidate_net_r','matched_training_id','matched_training_win_rate','matched_validation_win_rate','timeframe','research_group','rule','buffer_atr','role','experiment','geometry_pass_count','anchor_pass_count','trap_count','prefix_count','prefix_pass_count','retest_missing','retest_wins','retest_losses','policy','open_count','timeout_count','avg_holding_hours','max_holding_hours','blocked_count','flat','dimension','sl_count','mfe_pre_exit','mae_pre_exit','median_risk_atr','fee_r','gross_r','post_sl_sample','post_sl_target_pct','sl_before_1r','reach_pct','pre_exit_reach_pct','positive_years','max_win_streak','max_loss_streak','stage','pareto','years','worst','recovery','version','control','pattern','method','side','regime','year','status','nearest','max_risk_atr','horizon','holding_hours','max_closed','observed_net_r','rr','eligible','closed','wins','losses','win_pct','win_rate','net_r','profit_factor','drawdown_r','mean_r','expectancy','delta_net_r','source','research_status','reason','training_candidates','validation_candidates','validation_passed','trade_signature','equivalent_to','baseline_training_win_rate','best_training_win_rate','best_validation_win_rate','best_training_id','best_training_net_r','best_training_closed','best_training_pf','best_validation_id','best_validation_net_r','best_validation_closed','best_validation_pf','decision','count','sum','mean') if k in d]
        if not cols: continue
        n=len(d)
        if not full and n>50 and 'selected' not in name and 'qualification' not in name:
            if path.name.startswith(('v67','v70')) and {'wins','closed'}.issubset(d.columns):
                nobs=d.closed.clip(lower=1)
                rate=d.wins/nobs
                z=1.96
                d=d.assign(win_confidence=(rate+z*z/(2*nobs)-z*((rate*(1-rate)/nobs+z*z/(4*nobs*nobs))**.5))/(1+z*z/nobs)).sort_values(['win_confidence','closed'],ascending=False)
            elif 'net_r' in d: d=d.sort_values('net_r',ascending=False)
            d=d.head(50)
        lines.append(f'[{p.name}] {len(d)}/{n} rows'+(' (truncated)' if n>len(d) else ''))
        lines.append((d if full else d[cols].round(3)).to_csv(index=False).strip())
    return '\n'.join(lines)

def render(path,version='',tf='',start=None,end=None):
    import streamlit as st
    summary=compact(path,version,tf,start,end)
    if '[' not in summary: return
    Path(path,'AI_Evaluation_Summary.txt').write_text(summary,encoding='utf-8')
    with st.expander('AI Evaluation Summary — copy values',expanded=True):
        st.caption('Use the copy icon on the text block. Large tables show at most 50 rows each; full CSVs remain local.')
        st.code(summary,language=None)
        st.download_button('Download summary text',summary,'AI_Evaluation_Summary.txt',key='ai_summary_'+str(path))

def existing_reports():
    import streamlit as st
    root=Path.home()/'.btc_intelligence_v1'/'geometry_reports'
    folders=sorted({p.parent for p in root.rglob('*comparison*.csv')},key=lambda p:p.stat().st_mtime,reverse=True) if root.exists() else []
    if not folders:
        st.info('No existing comparison reports found.'); return
    runs=sorted(root.glob('runs/*/research_scope.json'),key=lambda p:p.stat().st_mtime,reverse=True)
    if runs and st.radio('Report scope',['All selected timeframes','Individual report'],horizontal=True)=='All selected timeframes':
        run=st.selectbox('Research run',[p.parent for p in runs],format_func=lambda p:p.name)
        render_consolidated(run)
        return
    p=st.selectbox('Existing report folder',folders,format_func=lambda p:str(p.relative_to(root)))
    render(p)
    if (p/'v62_best_validation.csv').exists() and (p/'research_scope.json').exists():
        from research_versions.v62_multi import leaderboard
        leaderboard(p)

def consolidated(run,version,full=False):
    run=Path(run)
    scope=json.loads((run/'research_scope.json').read_text(encoding='utf-8'))
    frames=scope.get('timeframes',[])
    lines=['AI EVALUATION | '+version+' | ALL SELECTED TIMEFRAMES',json.dumps(scope)]
    for tf in frames:
        p=run/tf/version
        lines.append('\n=== '+tf+' ===')
        if not p.is_dir() or not list(p.glob('*comparison*.csv')):
            lines.append('No report available; execution status unverified')
            continue
        lines.append(compact(p,version,tf,full=full))
    return '\n'.join(lines)

def render_consolidated(run):
    import streamlit as st
    scope=json.loads((run/'research_scope.json').read_text(encoding='utf-8'))
    frames=scope.get('timeframes',[])
    versions=sorted({p.name for tf in frames for p in (run/tf).glob('v*') if p.is_dir() and list(p.glob('*comparison*.csv'))})
    if not versions:
        st.info('No version reports available yet.'); return
    version=st.selectbox('Research version',versions,index=len(versions)-1,key='combined_version')
    st.dataframe([dict(timeframe=tf,status='Report available' if list((run/tf/version).glob('*comparison*.csv')) else 'Missing / unverified') for tf in frames],hide_index=True)
    summary=consolidated(run,version)
    st.code(summary,language=None)
    st.download_button('Download all timeframe summary',summary,'AI_Evaluation_All_Timeframes.txt')
    if st.checkbox('Prepare complete configuration export (all rows)',key='full_config_export'):
        full=consolidated(run,version,full=True)
        st.download_button('Download every configuration — all selected timeframes',full,'All_Timeframe_Configurations.txt')
