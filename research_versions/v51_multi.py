"""V4.4 exploratory fusion of positive V4.0 replay concepts."""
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
    if tf!='15M' or start<1640995200:
        st.warning('V5.1 requires 15M and dates from January 1 2022 onward.')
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
    check_cancel()
    q=simulate_entries(frame,indexed,buffer=.25,nearest=True,horizon=160,rr=3.).merge(f,on='signal_at',how='left',validate='many_to_one')
    q['formation_id']=q.pattern.astype(int); q['pattern']=q.formation_id.map(names)
    q=q[(q.signal_at>=start)&(q.entry_at<end)&(q.method=='Breakout')&(q.side==1)&q.momentum.fillna(False)&q.displacement.fillna(False)].copy()
    q['known_at']=q.signal_at+step
    q=pd.merge_asof(q.sort_values('known_at'),ctx[['available','mixed']].sort_values('available'),left_on='known_at',right_on='available',direction='backward',tolerance=14399)
    q=q[q.mixed.fillna(False)].copy()
    for seconds,name in ((3600,'h1'),(86400,'daily')):
        k=context(frame,step,seconds)[['available','swing_structure']].rename(columns={'available':name+'_available','swing_structure':name})
        q=pd.merge_asof(q.sort_values('known_at'),k.sort_values(name+'_available'),left_on='known_at',right_on=name+'_available',direction='backward',tolerance=seconds-1)
    vol=atr/c
    rank=vol.rolling(96*30,min_periods=96*7).quantile(.33).shift()
    upper=vol.rolling(96*30,min_periods=96*7).quantile(.67).shift()
    features=pd.DataFrame({'signal_at':frame.timestamp,'volatility':np.select([rank.isna()|upper.isna(),vol<rank,vol>upper],['UNKNOWN','LOW','HIGH'],default='MEDIUM')})
    if 'volume' in frame:
        v=frame.volume.astype(float); prior=v.shift().rolling(20).median()
        features['rvol']=v/prior.where(prior>0)
    else: features['rvol']=np.nan
    q=q.merge(features,on='signal_at',how='left',validate='many_to_one')
    q['strong']=q.formation_id.map(indexed.breakout_strength).eq('strong')
    mixed=q.h1.eq('MIXED'); high=q.volatility.eq('HIGH'); med=q.volatility.eq('MEDIUM'); rv=q.rvol.ge(2); strong=q.strong
    rules=[('C01 Control',pd.Series(True,index=q.index)),('C02 Mixed OR RVOL2',mixed|rv),('C03 Mixed OR high',mixed|high),('C04 Medium OR high',med|high),('C05 Candidate union',mixed|(rv&strong)|high),('C06 Medium/high AND RVOL2',(med|high)&rv)]
    t=frame.timestamp.to_numpy(); hi=h.to_numpy(); lo=l.to_numpy(); close=c.to_numpy()
    evidence=[]; rows=[]; groups=[]; targets=[]; progress=st.progress(0.); label_ui=st.empty()
    for n,(label,mask) in enumerate(rules):
        check_cancel(); label_ui.write('Diagnosing '+label)
        raw=q[mask.fillna(False)].sort_values(['entry_at','signal_at','formation_id','method'],kind='stable').drop_duplicates(['entry_at','side'])
        e,_=enforce(raw) if len(raw) else (raw,pd.DataFrame())
        details=[]
        for trade in e.to_dict('records'):
            check_cancel()
            if trade['status']=='CENSORED': continue
            i=int(np.searchsorted(t,trade['entry_at'])); j=int(np.searchsorted(t,trade['exit_at']))
            k=min(len(t),i+160); post=min(len(t),j+51)
            entry=trade['entry']; risk=entry-trade['sl']
            if risk<=0 or i>=len(t) or j>=len(t): continue
            # Exclude exit candle from excursions: its intrabar ordering is unknown.
            pre_hi=hi[i:j]; pre_lo=lo[i:j]
            mfe=max(0.,(pre_hi.max()-entry)/risk) if len(pre_hi) else 0.
            mae=max(0.,(entry-pre_lo.min())/risk) if len(pre_lo) else 0.
            full_mfe=max(0.,(hi[i:k].max()-entry)/risk)
            full_mae=max(0.,(entry-lo[i:k].min())/risk)
            post_target=float(np.any(hi[j+1:post]>=trade['tp'])) if trade['status']=='SL' and post==j+51 else np.nan
            gross=(trade['exit_price']-entry)/risk
            fee_r=.001*(entry+trade['exit_price'])/risk
            sig=int(np.searchsorted(t,trade['signal_at']))
            details.append(dict(**trade,experiment=label,year=pd.to_datetime(trade['entry_at'],unit='s',utc=True).year,
                mfe_pre_exit=mfe,mae_pre_exit=mae,mfe_160=full_mfe,mae_160=full_mae,full_horizon=k==i+160,
                post_sl_target_50=post_target,fee_r=fee_r,gross_r=gross,
                entry_gap_atr=(entry-close[sig])/atr.iloc[sig] if atr.iloc[sig]>0 else np.nan,
                risk_band='<=2' if trade['risk_atr']<=2 else '2-4' if trade['risk_atr']<=4 else '4-8' if trade['risk_atr']<=8 else '>8',
                failure_proxy='SL before 1R observed' if trade['status']=='SL' and mfe<1 else 'SL after 1R observed' if trade['status']=='SL' else trade['status']))
        d=pd.DataFrame(details); evidence.append(d)
        m=stats(e)
        row=dict(experiment=label,**m)
        if len(d):
            sl=d[d.status.eq('SL')]
            row.update(sl_count=len(sl),mfe_pre_exit=d.mfe_pre_exit.mean(),mae_pre_exit=d.mae_pre_exit.mean(),median_risk_atr=d.risk_atr.median(),fee_r=d.fee_r.sum(),gross_r=d.gross_r.sum(),post_sl_sample=sl.post_sl_target_50.count(),post_sl_target_pct=100*sl.post_sl_target_50.mean(),sl_before_1r=int((sl.mfe_pre_exit<1).sum()))
            for feature in ('h1','daily','volatility','risk_band','failure_proxy','year'):
                for value,g in d.groupby(feature,dropna=False):
                    groups.append(dict(experiment=label,dimension=feature,regime=str(value),**stats(g)))
            for rr in (0.5,1,1.5,2,3):
                z=d[d.full_horizon]
                targets.append(dict(experiment=label,rr=rr,count=len(z),reach_pct=100*z.mfe_160.ge(rr).mean(),pre_exit_reach_pct=100*d.mfe_pre_exit.ge(rr).mean()))
        rows.append(row)
        pd.DataFrame(rows).to_csv(path/'v51_comparison.csv',index=False)
        pd.DataFrame(groups).to_csv(path/'v51_regime_diagnostics.csv',index=False)
        pd.DataFrame(targets).to_csv(path/'v51_target_diagnostics.csv',index=False)
        pd.concat(evidence,ignore_index=True).to_csv(path/'v51_trade_evidence.csv',index=False)
        progress.progress((n+1)/len(rules))
        st.dataframe(pd.DataFrame([row]),hide_index=True)
    st.caption('Diagnostic only. Full horizon reach ignores original exit and is not a tradable counterfactual. Exit candle excluded from pre-exit excursions. Fee cost excludes embedded slippage. Pattern causality requires separate prefix replay.')
    st.dataframe(pd.DataFrame(rows),hide_index=True)
    st.dataframe(pd.DataFrame(targets),hide_index=True)
