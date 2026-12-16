import pandas as pd
import numpy as np

def pf(a):
    a=np.asarray(a,dtype=float); a=a[np.isfinite(a)]; gain=a[a>1e-9].sum(); loss=-a[a< -1e-9].sum()
    return gain/loss if loss>1e-9 else np.nan

def reports(rec):
    p=pd.concat([rec['refined'].assign(cohort='original'),rec['recovered_patterns'].assign(cohort='recovered')],ignore_index=True)
    p['depth_band']=pd.cut(p.depth_atr,[0,1,2,3,5,np.inf],include_lowest=True).astype(str)
    p['rise_band']=pd.cut(p.prior_rise_atr,[0,2,3,4,6,np.inf],include_lowest=True).astype(str)
    p['gate']=np.where(p.cohort.eq('recovered'),'experimental',p.significance)
    rec['geometry_audit']=p[['review_id','cohort','gate','depth_atr','prior_rise_atr','peak_gap_atr','depth_band','rise_band']]
    t=rec['trades']; d=rec['decisions']; keys=['cohort','mode','rule','review_id']
    if not t.empty:
        base=t[t.rule.eq('baseline') & t.net_r.gt(1e-9)][['cohort','mode','review_id','entry_stage','entry_time','net_r']].rename(columns={'entry_time':'time','net_r':'counterfactual_r'})
        base['time']=pd.to_datetime(base.time,utc=True); d=d.copy(); d['time']=pd.to_datetime(d.time,utc=True)
        missed=d[d.decision.ne('accepted')].merge(base,on=['cohort','mode','review_id','entry_stage','time'])
        captured=t.groupby(keys).net_r.sum().rename('actual_pattern_r').reset_index()
        missed=missed.merge(captured,on=keys,how='left'); missed['not_traded']=missed.actual_pattern_r.isna()
        rec['unique_missed']=missed.sort_values('time').drop_duplicates(keys)
        rec['unique_missed_summary']=rec['unique_missed'].groupby(['cohort','mode','rule','decision'],dropna=False).agg(patterns=('review_id','nunique'),not_traded=('not_traded','sum')).reset_index()
        rec['geometry_outcomes']=t[t.rule.eq('baseline')].merge(rec['geometry_audit'][['review_id','depth_band','rise_band']],on='review_id').groupby(['cohort','mode','depth_band','rise_band']).net_r.agg(['count','mean','sum']).reset_index()
    else:
        for n in ['unique_missed','unique_missed_summary','geometry_outcomes']: rec[n]=pd.DataFrame()
    return rec
