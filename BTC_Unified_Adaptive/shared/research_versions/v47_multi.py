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
    if tf!='15M' or (start,end)!=(1593475200,1640995200):
        st.warning('V4.7 discovery requires original 15M June 30 2020–December 31 2021 scope.')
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
    rules=[('Control',pd.Series(True,index=q.index)),('1H bullish',q.h1.eq('BULL')),('1H mixed',q.h1.eq('MIXED')),('1H bearish',q.h1.eq('BEAR')),('Daily bullish',q.daily.eq('BULL'))]
    rules += [(v+' volatility',q.volatility.eq(v)) for v in ('LOW','MEDIUM','HIGH')]
    rules += [(f'RVOL >= {v}',q.rvol.ge(v)) for v in (1.2,1.5,2.)]
    rules += [('Strong breakout',q.strong)]
    import json
    def evaluate(label,mask,stage):
        check_cancel()
        raw=q[mask.fillna(False)].sort_values(['entry_at','signal_at','formation_id','method'],kind='stable').drop_duplicates(['entry_at','side'])
        e,_=enforce(raw) if len(raw) else (raw,pd.DataFrame())
        m=stats(e)
        return dict(experiment=label,stage=stage,control='Pivot cap=inf horizon=160 RR=3.0',eligible=len(raw),**m),e
    rows=[]; ledgers=[]
    for label,mask in rules:
        row,e=evaluate(label,mask,'Individual')
        rows.append(row); ledgers.append(e.assign(experiment=label))
    control=rows[0]
    matched=control['closed']==85 and abs(control['net_r']-33.383)<.002
    # Exploratory shortlist: positive expectancy and adequate sample, not promotion.
    shortlist=[(label,mask) for (label,mask),m in zip(rules[1:],rows[1:]) if m['closed']>=30 and m['net_r']>0 and m['profit_factor']>=1.2]
    def family(label):
        return 'h1' if label.startswith('1H') else 'volatility' if label.endswith('volatility') else 'rvol' if label.startswith('RVOL') else label
    combos=[group for n in (2,3) for group in itertools.combinations(shortlist,n) if len({family(x[0]) for x in group})==n]
    progress=st.progress(0.)
    for i,group in enumerate(combos):
        label=' AND '.join(x[0] for x in group)
        mask=pd.Series(True,index=q.index)
        for _,m in group: mask &= m.fillna(False)
        row,e=evaluate(label,mask,'Combination')
        rows.append(row); ledgers.append(e.assign(experiment=label))
        progress.progress((i+1)/len(combos))
    report=pd.DataFrame(rows)
    report['delta_net_r']=report.net_r-control['net_r']
    good=matched&(report.closed>=50)&(report.profit_factor>=control['profit_factor'])&(report.net_r>control['net_r'])&(report.drawdown_r<=control['drawdown_r'])
    report['decision']=np.where(good,'Candidate improvement','Retain control / review')
    winner=report[good].sort_values(['net_r','drawdown_r'],ascending=[False,True]).iloc[0] if good.any() else report.iloc[0]
    report.loc[report.experiment.eq(winner.experiment),'decision']='Selected in-sample' if matched else 'Control mismatch — blocked'
    if not matched: st.warning('Control mismatch: configuration freeze blocked.')
    report.to_csv(path/'v47_comparison.csv',index=False)
    report[report.experiment.eq(winner.experiment)].to_csv(path/'v47_selected.csv',index=False)
    ledger=pd.concat(ledgers,ignore_index=True)
    ledger.to_csv(path/'v47_trades.csv',index=False)
    ledger.groupby(['experiment','status']).net_r.agg(['count','sum','mean']).to_csv(path/'v47_exit_diagnostics.csv')
    ledger['year']=pd.to_datetime(ledger.entry_at,unit='s',utc=True).dt.year
    ledger.groupby(['experiment','year']).net_r.agg(['count','sum','mean']).to_csv(path/'v47_yearly.csv')
    if matched:
        (path/'v47_frozen.json').write_text(json.dumps(dict(pattern='Ascending Channel',method='Breakout',side=1,timeframe=tf,start=int(start),end=int(end),nearest=True,buffer=.25,max_risk_atr=None,horizon=160,rr=3.,filters=[] if winner.experiment=='Control' else winner.experiment.split(' AND '),status='In-sample only'),indent=2))
    st.write('Shortlisted filters:',len(shortlist),'Combinations:',len(combos))
    st.dataframe(report,hide_index=True)
    st.caption('Selected: '+winner.experiment+' — independent validation still required.')
