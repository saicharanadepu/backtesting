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
        st.warning('V5.1.1 requires 15M and dates from January 1 2022 onward.')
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
    from local_geometry_entries import swing_structure_context
    t=frame.timestamp.to_numpy()
    o,h,l,c=[frame[k].to_numpy(float) for k in ('open','high','low','close')]
    structure=swing_structure_context(frame)
    bearish=structure.structure_event.isin(['BEAR_CHOCH','BEAR_BOS']).to_numpy()
    policies=[('40h control',160),('24h',96),('48h',192),('72h',288),('7 days',672),('SL/TP only',None),('Structural exit',None)]
    rows=[]; ledgers=[]; exits=[]; progress=st.progress(0.); status=st.empty()
    for p,(policy,bars) in enumerate(policies):
        check_cancel()
        status.write('Evaluating '+policy)
        # Replay all eligible entries before enforcing non-overlap.
        z=q.copy()
        for idx,trade in z.iterrows():
            check_cancel()
            i=int(np.searchsorted(t,trade.entry_at))
            end_i=min(len(t),i+bars) if bars is not None else len(t)
            j=end_i-1; raw=c[j]
            reason='TIMEOUT' if bars is not None and end_i-i==bars else 'CENSORED'
            stop_hits=np.flatnonzero(l[i:end_i]<=trade.sl)
            target_hits=np.flatnonzero(h[i:end_i]>=trade.tp)
            candidates=[]
            if len(stop_hits): candidates.append((i+stop_hits[0],0,'SL'))
            if len(target_hits): candidates.append((i+target_hits[0],1,'TP'))
            if policy=='Structural exit':
                events=np.flatnonzero(bearish[i:max(i,end_i-1)])
                if len(events): candidates.append((i+events[0]+1,2,'STRUCTURE'))
            if candidates:
                j,_,reason=min(candidates)
                raw=min(o[j],trade.sl) if reason=='SL' else trade.tp if reason=='TP' else o[j]
            price=raw*(1-.0005)
            net=(price-trade.entry-.001*(trade.entry+price))/(trade.entry-trade.sl)
            z.loc[idx,['exit_at','exit_price','status','net_r']]=[int(t[j]),price,reason,net if reason!='CENSORED' else np.nan]
        for label,mask in rules:
            check_cancel()
            raw=z.loc[mask.fillna(False)].sort_values(['entry_at','signal_at','formation_id','method'],kind='stable').drop_duplicates(['entry_at','side'])
            e,a=enforce(raw) if len(raw) else (raw,pd.DataFrame())
            e=e.copy()
            e['outcome']=np.select([e.status.eq('CENSORED'),e.net_r.gt(0),e.net_r.lt(0)],['OPEN','WIN','LOSS'],default='FLAT')
            e['holding_hours']=(e.exit_at-e.entry_at+step)/3600
            closed=e[e.status.ne('CENSORED')]
            m=stats(e)
            row=dict(experiment=label,policy=policy,**m,open_count=int(e.status.eq('CENSORED').sum()),timeout_count=int(e.status.eq('TIMEOUT').sum()),avg_holding_hours=closed.holding_hours.mean(),max_holding_hours=closed.holding_hours.max(),blocked_count=len(raw)-len(e))
            rows.append(row)
            ledgers.append(e.assign(experiment=label,policy=policy))
            for reason,g in closed.groupby('status'):
                exits.append(dict(experiment=label,policy=policy,status=reason,count=len(g),net_r=g.net_r.sum()))
            pd.DataFrame(rows).to_csv(path/'v511_comparison.csv',index=False)
            pd.DataFrame(exits).to_csv(path/'v511_exit_diagnostics.csv',index=False)
            pd.concat(ledgers,ignore_index=True).to_csv(path/'v511_trades.csv',index=False)
        progress.progress((p+1)/len(policies))
        st.dataframe(pd.DataFrame(rows[-len(rules):]),hide_index=True)
    st.caption('WIN/LOSS based on net R; OPEN and FLAT retained for audit. Structural exit uses confirmed bearish event and next open; SL/TP priority on same candle is conservative. Research only.')
    st.dataframe(pd.DataFrame(rows),hide_index=True)
