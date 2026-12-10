"""V5.2: geometry and entry audit; no automatic strategy promotion."""
from pathlib import Path
import numpy as np
import pandas as pd
from local_geometry_entries import simulate_entries
from local_pattern_geometry import scan_geometry
from research_versions.v39_multi import context,stats
from trade_execution_policy import enforce

def run(frame,found,step,start,end,tf,report_dir,check_cancel):
    import streamlit as st
    if tf!='15M':
        st.warning('V5.2 pilot requires 15M'); return
    path=Path(report_dir); path.mkdir(parents=True,exist_ok=True)
    frame=frame[frame.timestamp+step<=end].reset_index(drop=True)
    f=found[found.pattern.eq('Ascending Channel')].reset_index(drop=True).copy()
    if f.empty:
        st.warning('No Ascending Channel formations'); return
    t=frame.timestamp.to_numpy()
    o,h,l,c=[frame[k].to_numpy(float) for k in ('open','high','low','close')]
    prev=np.r_[c[0],c[:-1]]
    atr=pd.Series(np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev)))).rolling(14).mean().to_numpy()
    v=frame.volume.astype(float) if 'volume' in frame else pd.Series(np.nan,index=frame.index)
    rv=(v/v.shift().rolling(20).median().replace(0,np.nan)).to_numpy()
    records=[]; progress=st.progress(0.)
    for n,r in enumerate(f.to_dict('records')):
        check_cancel()
        i=int(np.searchsorted(t,r['detected_at'])); pts=r['swing_indices']; first=min(pts)
        a=atr[i]; x=np.arange(first,i+1)-i
        U=r['boundary_upper']+r['upper_slope']*x; L=r['boundary_lower']+r['lower_slope']*x
        width=U-L
        parallel=abs(r['upper_slope']-r['lower_slope'])*max(1,i-first)/max(a,abs(width[-1]),1e-12)
        containment=np.mean((c[first:i+1]<=U+.25*a)&(c[first:i+1]>=L-.25*a))
        valid=r['boundary_method']=='fitted pivot trendlines' and min(width)>0 and min(r['upper_slope'],r['lower_slope'])>0 and parallel<=.3 and containment>=.8
        b=int(np.searchsorted(t,r['breakout_at'])) if pd.notna(r['breakout_at']) else -1
        bullish=b>=0 and b<len(t) and r['breakout_side']==1
        records.append(dict(formation_id=n,detected_at=r['detected_at'],geometry_score=r['geometry_score'],parallel_error=parallel,containment=containment,geometry_pass=valid,anchors_confirmed=max(pts)+3<=i,breakout_side=r['breakout_side'],breakout_at=r['breakout_at'],retest_at=r['retest_at'],failure_at=r['failure_at'],followup_bars=r['followup_bars'],trap_proxy=bool(bullish and pd.notna(r['failure_at'])),rvol=rv[b] if bullish else np.nan,momentum_atr=(c[b]-c[b-3])/atr[b] if bullish and b>=3 else np.nan,body_atr=(c[b]-o[b])/atr[b] if bullish else np.nan))
        if n%100==0: progress.progress(.3*(n+1)/len(f))
    audit=pd.DataFrame(records)
    audit.to_csv(path/'v52_formation_evidence.csv',index=False)
    # Prefix replay on a deterministic bounded sample. Compare only fields known at cutoff.
    checks=[]
    sample=f.sort_values('detected_at').iloc[np.unique(np.linspace(0,len(f)-1,min(8,len(f)),dtype=int))]
    for _,r in sample.iterrows():
        check_cancel()
        i=int(np.searchsorted(t,r.detected_at))
        replay=scan_geometry(frame.iloc[:i+1],progress=lambda n,total: check_cancel())
        matches=replay[(replay.pattern==r.pattern)&(replay.detected_at==r.detected_at)]
        matches=matches[matches.swing_indices.map(lambda p:list(p)==list(r.swing_indices))]
        same=len(matches)>0 and all(np.isclose(float(matches.iloc[0][k]),float(r[k]),equal_nan=True) for k in ('geometry_score','boundary_upper','boundary_lower','upper_slope','lower_slope'))
        checks.append(dict(detected_at=r.detected_at,formation_id=int(r.name),prefix_match=bool(same)))
        pd.DataFrame(checks).to_csv(path/'v52_prefix_audit.csv',index=False)
    f['pattern']=f.index.astype(str)
    q=simulate_entries(frame,f,buffer=.25,nearest=True,horizon=96,rr=3.)
    q['formation_id']=q.pattern.astype(int)
    q=q[(q.side==1)&(q.signal_at>=start)&(q.entry_at<end)&q.method.isin(['Early','Breakout','Retest','Strong Retest'])].copy()
    q=q.merge(audit[['formation_id','geometry_pass','trap_proxy']],on='formation_id',how='left')
    q['known_at']=q.signal_at+step
    for sec,name in ((3600,'h1'),(14400,'h4'),(86400,'daily')):
        k=context(frame,step,sec)[['available','swing_structure']].rename(columns={'available':name+'_available','swing_structure':name})
        q=pd.merge_asof(q.sort_values('known_at'),k.sort_values(name+'_available'),left_on='known_at',right_on=name+'_available',direction='backward',tolerance=sec-1)
    ix=np.searchsorted(t,q.signal_at.to_numpy(dtype=float)).astype(int)
    q['signal_rvol']=rv[ix]
    q['signal_momentum']=(c[ix]-c[np.maximum(0,ix-3)])/atr[ix]
    q['signal_body']=(c[ix]-o[ix])/atr[ix]
    rows=[]; trades=[]
    for method in ('Early','Breakout','Retest','Strong Retest'):
        base=q[q.method.eq(method)]
        for label,mask in [('Unfiltered',pd.Series(True,index=base.index)),('Geometry',base.geometry_pass),('Volume momentum',base.signal_rvol.ge(2)&base.signal_momentum.ge(.5)&base.signal_body.ge(.7)),('HTF bullish',base.h1.eq('BULL')&base.h4.eq('BULL')),('HTF mixed',base.h4.eq('MIXED')),('Geometry + volume',base.geometry_pass&base.signal_rvol.ge(2))]:
            check_cancel()
            raw=base[mask.fillna(False)].sort_values(['entry_at','signal_at','formation_id']).drop_duplicates(['entry_at','side'])
            e,_=enforce(raw) if len(raw) else (raw,pd.DataFrame())
            rows.append(dict(experiment=label,method=method,eligible=len(raw),**stats(e)))
            trades.append(e.assign(experiment=label))
            pd.DataFrame(rows).to_csv(path/'v52_comparison.csv',index=False)
    pd.concat(trades,ignore_index=True).to_csv(path/'v52_trades.csv',index=False)
    # Matched formation event study, not portfolio results; absent retest means no entry.
    pairs=q[q.method.isin(['Breakout','Retest'])].pivot_table(index='formation_id',columns='method',values='net_r',aggfunc='first')
    if 'Breakout' in pairs:
        ret=pairs['Retest'] if 'Retest' in pairs else pd.Series(np.nan,index=pairs.index)
        loss=pairs.Breakout.lt(0)
        matched=pd.DataFrame([dict(experiment='Breakout losses',count=int(loss.sum()),retest_missing=int((loss&ret.isna()).sum()),retest_wins=int((loss&ret.gt(0)).sum()),retest_losses=int((loss&ret.lt(0)).sum()))])
        matched.to_csv(path/'v52_retest_diagnostics.csv',index=False)
    summary=pd.DataFrame([dict(experiment='Formation audit',count=len(audit),geometry_pass_count=int(audit.geometry_pass.sum()),anchor_pass_count=int(audit.anchors_confirmed.sum()),trap_count=int(audit.trap_proxy.sum()),prefix_count=len(checks),prefix_pass_count=sum(x['prefix_match'] for x in checks))])
    summary.to_csv(path/'v52_audit_comparison.csv',index=False)
    progress.progress(1.)
    st.dataframe(summary,hide_index=True); st.dataframe(pd.DataFrame(rows),hide_index=True)
    st.caption('Geometry thresholds are exploratory. Trap proxy is retrospective, never an entry filter. Prefix replay samples eight formations at detection, not exhaustive causality proof. Early requires a directional formation; neutral channels may yield no Early entries. Fixed 24h research horizon.')
