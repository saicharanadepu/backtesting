import numpy as np
import pandas as pd
from local_geometry_entries import simulate_entries,swing_structure_context

def context(frame,step,seconds):
    d=frame.assign(bucket=frame.timestamp//seconds*seconds)
    g=d.groupby('bucket').agg(open=('open','first'),high=('high','max'),low=('low','min'),close=('close','last'),count=('timestamp','size')).reset_index().rename(columns={'bucket':'timestamp'})
    g=g[g['count']==seconds//step].reset_index(drop=True)
    s=swing_structure_context(g).reset_index(drop=True)
    s['available']=g.timestamp+seconds
    for side in (1,-1):
        level=g.low.shift().rolling(10).min() if side==1 else g.high.shift().rolling(10).max()
        extreme=g.low if side==1 else g.high
        s['sweep_'+str(side)]=((side*(extreme-level)<0)&(side*(g.close-level)>0)).rolling(3,min_periods=1).max().astype(bool)
    s['recent_event']=s.structure_event.replace('NONE',np.nan).ffill(limit=3).fillna('NONE')
    return s

def candles(frame):
    o,h,l,c=[frame[k] for k in ('open','high','low','close')]
    span=(h-l).replace(0,np.nan); body=(c-o).abs()
    out=pd.DataFrame({'signal_at':frame.timestamp})
    for side in (1,-1):
        direction=side*(c-o)>0
        engulf=direction&(side*(c.shift()-o.shift())<0)&(np.minimum(o,c)<=np.minimum(o.shift(),c.shift()))&(np.maximum(o,c)>=np.maximum(o.shift(),c.shift()))
        wick=np.minimum(o,c)-l if side==1 else h-np.maximum(o,c)
        opposite=h-np.maximum(o,c) if side==1 else np.minimum(o,c)-l
        pin=direction&(wick>=2*body)&(wick>=.5*span)&(opposite<=.25*span)
        star=direction&(side*(c.shift(2)-o.shift(2))<0)&(body.shift()<.35*span.shift())&(side*(c-(o.shift(2)+c.shift(2))/2)>0)
        impulse=direction&(body>=.7*span)&(side*(c-c.shift())>0)
        out['candle_'+str(side)]=np.select([engulf,pin,star,impulse],['Engulfing','Rejection wick','Star','Displacement body'],default='NONE')
    return out

def stats(g):
    closed=g[g.status.ne('CENSORED')&g.net_r.notna()]
    x=closed.net_r; n=len(x); w=int((x>0).sum()); l=int((x<0).sum())
    gain=x.clip(lower=0).sum(); loss=-x.clip(upper=0).sum()
    eq=closed.groupby('exit_at').net_r.sum().sort_index().cumsum()
    return dict(trades=len(g),closed=n,wins=w,losses=l,flat=n-w-l,win_pct=100*w/n if n else np.nan,loss_pct=100*l/n if n else np.nan,net_r=x.sum(),profit_factor=gain/loss if loss else (np.inf if gain else np.nan),drawdown_r=(eq.cummax().clip(lower=0)-eq).max() if len(eq) else 0)

def run(frame,found,step,start,end,tf,report_dir,check_cancel):
    import streamlit as st
    from pathlib import Path
    from trade_execution_policy import enforce
    import hashlib
    if step!=900: return
    check_cancel()
    frame=frame[frame.timestamp+step<=end].reset_index(drop=True)
    indexed=found.reset_index(drop=True).copy()
    names=indexed.pattern.to_dict()
    indexed['pattern']=indexed.index.astype(str)
    base=simulate_entries(frame,indexed)
    if base.empty: return
    base['formation_id']=base.pattern.astype(int)
    base['pattern']=base.formation_id.map(names)
    base=base[(base.signal_at>=start)&(base.entry_at<end)].copy()
    base.loc[base.exit_at>=end,'status']='CENSORED'
    base.loc[base.status.eq('CENSORED'),'net_r']=np.nan
    base['known_at']=base.signal_at+step
    ctx=context(frame,step,3600)
    ctx['previous_structure']=ctx.swing_structure.shift()
    ctx['previous_event']=ctx.structure_event.shift()
    base=pd.merge_asof(base.sort_values('known_at'),ctx.add_prefix('h1_').sort_values('h1_available'),left_on='known_at',right_on='h1_available',direction='backward',tolerance=3599)
    desired=np.where(base.side.eq(1),'BULL','BEAR')
    aligned=base.h1_swing_structure.eq(desired)
    sweep=pd.Series(np.where(base.side.eq(1),base['h1_sweep_1'].eq(True),base['h1_sweep_-1'].eq(True)),index=base.index)
    event=base.h1_recent_event.fillna('NONE')
    bos=event.eq(pd.Series(np.where(base.side.eq(1),'BULL_BOS','BEAR_BOS'),index=base.index))
    choch=event.eq(pd.Series(np.where(base.side.eq(1),'BULL_CHOCH','BEAR_CHOCH'),index=base.index))
    # Pullback proxy: aligned structure with a recent sweep or fresh BOS after mixed structure.
    pullback=aligned&(sweep|(bos&base.h1_previous_structure.eq('MIXED')))
    adaptive=(aligned&(bos|sweep))|(choch&sweep)
    rules={'V3.0 Baseline':pd.Series(True,index=base.index),'V3.3.1 Alignment':aligned,'V3.3.2 Sweep reclaim':sweep,'V3.3.3 BOS':bos,'V3.3.4 CHoCH':choch,'V3.3.5 Pullback proxy':pullback,'V3.3.6 Adaptive':adaptive}
    path=Path(report_dir); path.mkdir(parents=True,exist_ok=True)
    summaries=[]; details=[]; audits=[]; rejected=[]
    progress=st.progress(0.)
    for n,(version,mask) in enumerate(rules.items()):
        check_cancel()
        ordered=base.loc[mask].sort_values(['entry_at','signal_at','formation_id','method'],kind='stable')
        dup=ordered.duplicated(['entry_at','side'])
        executed,audit=enforce(ordered.loc[~dup])
        executed['version']=version; audit['version']=version
        details.append(executed); audits.append(audit)
        rejected.append(base.loc[~mask,['formation_id','pattern','method','side','signal_at']].assign(version=version,reason='rule_not_confirmed'))
        for side in ('ALL',1,-1):
            g=executed if side=='ALL' else executed[executed.side==side]
            raw=ordered if side=='ALL' else ordered[ordered.side==side]
            original=base if side=='ALL' else base[base.side==side]
            dups=ordered.loc[dup] if side=='ALL' else ordered.loc[dup&ordered.side.eq(side)]
            summaries.append(dict(version=version,scope='portfolio',side=side,raw_signals=len(original),confirmation_rejections=len(original)-len(raw),duplicate_signals=len(dups),execution_rejections=len(raw)-len(dups)-len(g),**stats(g)))
        for key,g in executed.groupby(['pattern','method','side']):
            summaries.append(dict(version=version,scope='executed_pattern',pattern=key[0],method=key[1],side=key[2],**stats(g)))
        progress.progress((n+1)/len(rules))
    report=pd.DataFrame(summaries); evidence=pd.concat(details,ignore_index=True)
    report.to_csv(path/f'v33_comparison_{tf}.csv',index=False)
    evidence.to_csv(path/f'v33_trade_evidence_{tf}.csv',index=False)
    pd.concat(audits,ignore_index=True).to_csv(path/f'v33_execution_audit_{tf}.csv',index=False)
    pd.concat(rejected,ignore_index=True).to_csv(path/f'v33_rejections_{tf}.csv',index=False)
    # Persist each completed run separately, with scope and source fingerprints.
    import json
    from datetime import datetime,timezone
    history=Path.home()/'.btc_intelligence_v1'/'master_research_history'
    history.mkdir(parents=True,exist_ok=True)
    digest=hashlib.sha256(pd.util.hash_pandas_object(frame[['timestamp','open','high','low','close']],index=False).values.tobytes()).hexdigest()
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    dest=history/f'V33_{tf}_{start}_{end}_{stamp}'
    dest.mkdir()
    report.to_csv(dest/'comparison.csv',index=False)
    (dest/'scope.json').write_text(json.dumps(dict(version='V3.3',start=int(start),end=int(end),timeframe=tf,dataset_hash=digest,patterns=sorted(set(names.values())),source_hash=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),rules=list(rules),decision='PENDING_REVIEW'),indent=2),encoding='utf-8')
    st.subheader('V3.3 · isolated 1H structure')
    st.caption('Confirmed 1H candles only. Original entry, SL and TP. Pullback is a proxy, not a level-retest detector.')
    st.dataframe(report[report.scope.eq('portfolio')],hide_index=True)
    st.dataframe(report[report.scope.eq('executed_pattern')],hide_index=True)
    st.download_button('Download V3.3 comparison',report.to_csv(index=False),'v33_comparison_15M.csv',key='v33_comparison_'+tf)
    st.download_button('Download V3.3 trades',evidence.to_csv(index=False),'v33_trade_evidence_15M.csv',key='v33_evidence_'+tf)
    st.caption(f'Persistent research summary: {dest}')
