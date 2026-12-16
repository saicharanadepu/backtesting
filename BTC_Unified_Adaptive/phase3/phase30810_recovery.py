import pandas as pd

def missed_report(trades, decisions):
    if trades.empty or decisions.empty: return pd.DataFrame(),pd.DataFrame()
    base=trades[(trades.rule=='baseline') & (trades.mode!='lifecycle') & (trades.net_r>0)]
    keys=['cohort','review_id','entry_stage']
    winners=base[keys+['net_r']].rename(columns={'net_r':'baseline_net_r'}).drop_duplicates(keys)
    detail=decisions.merge(winners,on=keys,how='inner')
    detail=detail[detail.rule!='baseline'].copy()
    detail['missed_at_stage']=detail.decision!='accepted'
    # Distinguish stage rejection from pattern capture elsewhere in the lifecycle.
    captured=trades[['cohort','mode','rule','review_id']].drop_duplicates().assign(pattern_captured=True)
    detail=detail.merge(captured,on=['cohort','mode','rule','review_id'],how='left')
    detail['pattern_captured']=detail.pattern_captured.eq(True)
    detail['missed_pattern']=~detail.pattern_captured
    summary=detail.groupby(['cohort','mode','rule'],as_index=False).agg(winning_baseline_stages=('review_id','size'),missed_stages=('missed_at_stage','sum'),missed_pattern_stage_rows=('missed_pattern','sum'))
    return detail,summary
