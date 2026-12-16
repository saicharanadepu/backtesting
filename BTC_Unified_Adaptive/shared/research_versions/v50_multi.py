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
        st.warning('V5.0 requires 15M and dates from January 1 2022 onward.')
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
    rows=[]; annual=[]; monthly=[]; ledgers=[]; audits=[]
    progress=st.progress(0.)
    def metrics(e):
        m=stats(e)
        z=e[(e.status!='CENSORED')&e.net_r.notna()].sort_values('exit_at')
        streak=win=loss=0
        for v in z.net_r:
            streak=max(0,streak)+1 if v>0 else min(0,streak)-1 if v<0 else 0
            win=max(win,streak); loss=max(loss,-streak)
        return dict(**m,expectancy=m['net_r']/m['closed'] if m['closed'] else 0,max_win_streak=win,max_loss_streak=loss)
    years=range(pd.to_datetime(start,unit='s',utc=True).year,pd.to_datetime(end-1,unit='s',utc=True).year+1)
    for i,(label,mask) in enumerate(rules):
        check_cancel()
        raw=q[mask.fillna(False)].sort_values(['entry_at','signal_at','formation_id','method'],kind='stable').drop_duplicates(['entry_at','side'])
        e,a=enforce(raw) if len(raw) else (raw,pd.DataFrame())
        ledgers.append(e.assign(experiment=label)); audits.append(a.assign(experiment=label))
        dates=pd.to_datetime(e.entry_at,unit='s',utc=True)
        for y in years:
            annual.append(dict(experiment=label,year=y,**metrics(e[dates.dt.year.eq(y)])))
        for month in pd.period_range(pd.to_datetime(start,unit='s',utc=True).tz_localize(None),pd.to_datetime(end-1,unit='s',utc=True).tz_localize(None),freq='M'):
            monthly.append(dict(experiment=label,month=str(month),**metrics(e[dates.dt.strftime('%Y-%m').eq(str(month))])))
        rows.append(dict(experiment=label,eligible=len(raw),**metrics(e)))
        progress.progress((i+1)/len(rules))
    report=pd.DataFrame(rows); yearly=pd.DataFrame(annual); months=pd.DataFrame(monthly)
    report['positive_years']=report.experiment.map(yearly.assign(pos=yearly.net_r>0).groupby('experiment').pos.sum())
    report['decision']=np.where((report.closed>=50)&(report.net_r>0)&(report.profit_factor>=1.2),'Pass aggregate screen','Review / insufficient evidence')
    report.to_csv(path/'v50_comparison.csv',index=False)
    yearly.to_csv(path/'v50_yearly.csv',index=False)
    months.to_csv(path/'v50_monthly.csv',index=False)
    ledger=pd.concat(ledgers,ignore_index=True)
    ledger.to_csv(path/'v50_trades.csv',index=False)
    pd.concat(audits,ignore_index=True).to_csv(path/'v50_audit.csv',index=False)
    ledger.groupby(['experiment','status']).net_r.agg(['count','sum','mean']).to_csv(path/'v50_exit_diagnostics.csv')
    st.dataframe(report,hide_index=True)
    st.dataframe(yearly,hide_index=True)
    heatmap=months.pivot(index='experiment',columns='month',values='net_r')
    st.dataframe(heatmap.style.map(lambda v: 'background-color: #d1fae5; color: #14532d' if v>0 else 'background-color: #fee2e2; color: #7f1d1d' if v<0 else ''))
    st.caption('Frozen rules; continuous execution across years, attribution by entry date. Previously inspected periods are not untouched holdouts. Aggregate screen is not proof of robustness.')
