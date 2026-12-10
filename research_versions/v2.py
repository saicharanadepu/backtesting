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
    if step!=900: return
    frame=frame[frame.timestamp+step<=end].reset_index(drop=True)
    indexed=found.reset_index(drop=True).copy()
    names=indexed.pattern.to_dict()
    indexed['pattern']=indexed.index.astype(str)
    base=simulate_entries(frame,indexed)
    base['formation_id']=base.pattern.astype(int)
    base['pattern']=base.formation_id.map(names)
    base=base[(base.signal_at>=start)&(base.entry_at<end)].copy()
    if base.empty: return
    t=frame.timestamp.to_numpy()
    o,h,l,c=[frame[k].to_numpy(float) for k in ('open','high','low','close')]
    prev=np.r_[c[:1],c[:-1]]
    atr=pd.Series(np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev)))).rolling(14).mean().to_numpy()
    ctx=candles(frame)
    ctx['known_at']=ctx.signal_at+step
    for seconds,label in ((3600,'h1'),(14400,'h4')):
        x=context(frame,step,seconds).add_prefix(label+'_')
        ctx=pd.merge_asof(ctx,x.sort_values(label+'_available'),left_on='known_at',right_on=label+'_available',direction='backward')
    records=ctx.to_dict('records')
    rows=[]; rejected=[]
    progress=st.progress(0)
    for n,row in enumerate(base.to_dict('records')):
        if n%500==0:
            check_cancel()
            progress.progress(n/max(1,len(base)))
        i=int(np.searchsorted(t,row['signal_at'])); side=int(row['side'])
        desired='BULL' if side==1 else 'BEAR'
        chosen=None; reason='confirmation_timeout'
        for j in range(i,min(i+5,len(t)-1)):
            if (l[j]<=row['sl'] if side==1 else h[j]>=row['sl']):
                reason='structure_invalidated'; break
            x=records[j]
            candle=x['candle_'+str(side)]
            event=x['h1_recent_event']
            shift=event in (('BULL_CHOCH','BULL_BOS','UP_BREAK') if side==1 else ('BEAR_CHOCH','BEAR_BOS','DOWN_BREAK'))
            sweep=x['h1_sweep_'+str(side)]==True
            aligned=x['h1_swing_structure']==desired
            regime=x['h4_swing_structure']
            if candle=='NONE' or not (aligned or shift or sweep): continue
            # 4H is recorded, not a directional veto.
            chosen=(j,x,candle,shift,sweep,aligned); break
        if chosen is None:
            rejected.append(dict(formation_id=row['formation_id'],pattern=row['pattern'],method=row['method'],side=side,signal_at=row['signal_at'],reason=reason)); continue
        j,x,candle,shift,sweep,aligned=chosen
        # Latest confirmed local pivot or the confirmation-window extreme.
        series=l if side==1 else -h
        pivots=[k for k in range(max(2,i-20),j-1) if series[k]<min(series[k-2:k]) and series[k]<min(series[k+1:k+3])]
        anchor=min(pivots[-1],i) if pivots else i
        stop=(min(l[anchor:j+1]) if side==1 else max(h[anchor:j+1]))-side*.25*atr[j]
        entry=o[j+1]*(1+side*.0005); risk=side*(entry-stop)
        if not np.isfinite(risk) or risk<=0 or risk>6*atr[j]:
            rejected.append(dict(formation_id=row['formation_id'],pattern=row['pattern'],method=row['method'],side=side,signal_at=row['signal_at'],reason='invalid_or_wide_stop')); continue
        target=entry+side*2*risk
        limit=min(len(t),j+81); k=limit-1; raw=c[k]
        status='TIMEOUT' if limit-j-1==80 else 'CENSORED'
        for z in range(j+1,limit):
            if (l[z]<=stop if side==1 else h[z]>=stop):
                k=z; raw=min(o[z],stop) if side==1 else max(o[z],stop); status='SL'; break
            if (h[z]>=target if side==1 else l[z]<=target):
                k=z; raw=target; status='TP'; break
        exit_price=raw*(1-side*.0005)
        net=(side*(exit_price-entry)-.001*(entry+exit_price))/risk
        rows.append(dict(row,original_signal_at=row['signal_at'],signal_at=int(t[j]),entry_at=int(t[j+1]),entry=entry,sl=stop,tp=target,exit_at=int(t[k]),exit_price=exit_price,status=status,net_r=net if status!='CENSORED' else np.nan,risk_atr=risk/atr[j],delay_bars=j-i,candle=candle,h4_regime=x['h4_swing_structure'],h1_structure=x['h1_swing_structure'],h1_event=x['h1_recent_event'],h1_sweep=sweep,entry_reason='1H aligned' if aligned else '1H structure shift' if shift else '1H liquidity reclaim',stop_reason='confirmed pivot / confirmation extreme + 0.25 ATR'))
    progress.progress(1.)
    enhanced=pd.DataFrame(rows) if rows else base.iloc[:0].copy()
    path=Path(report_dir); path.mkdir(parents=True,exist_ok=True)
    summaries=[]; details=[]
    for version,ledger in [('Baseline',base),('Adaptive MTF V2',enhanced)]:
        check_cancel()
        # Deterministic priority, no future outcome used. Same direction and entry candle are one opportunity.
        ordered=ledger.sort_values(['entry_at','signal_at','formation_id','method'],kind='stable')
        dup=ordered.duplicated(['entry_at','side'])
        unique=ordered.loc[~dup]
        executed,audit=enforce(unique)
        audit['version']=version
        audit.to_csv(path/f'mtf_execution_audit_{version.replace(" ","_")}_{tf}.csv',index=False)
        ordered.loc[dup].to_csv(path/f'mtf_duplicates_{version.replace(" ","_")}_{tf}.csv',index=False)
        executed['version']=version
        details.append(executed)
        for side in ('ALL',1,-1):
            g=executed if side=='ALL' else executed[executed.side==side]
            raw=ordered if side=='ALL' else ordered[ordered.side==side]
            dups=ordered.loc[dup] if side=='ALL' else ordered.loc[dup & ordered.side.eq(side)]
            summaries.append(dict(version=version,side=side,raw_signals=len(raw),duplicate_signals=len(dups),position_active_rejections=len(raw)-len(dups)-len(g),**stats(g)))
        for key,g in executed.groupby(['pattern','method','side']):
            summaries.append(dict(version=version,pattern=key[0],method=key[1],side=key[2],**stats(g)))
    report=pd.DataFrame(summaries)
    evidence=pd.concat(details,ignore_index=True)
    report.to_csv(path/f'mtf_confirmation_comparison_{tf}.csv',index=False)
    evidence.to_csv(path/f'mtf_trade_evidence_{tf}.csv',index=False)
    pd.DataFrame(rejected).to_csv(path/f'mtf_confirmation_rejections_{tf}.csv',index=False)
    st.subheader('MTF V2 · chronological execution')
    st.caption('One active position per version; four-bar confirmation window; 4H context is not a veto.')
    st.dataframe(report,hide_index=True)
    st.download_button('Download MTF comparison',report.to_csv(index=False),'mtf_confirmation_comparison.csv',key='mtf_comparison_'+tf)
    st.download_button('Download individual trades',evidence.to_csv(index=False),'mtf_trade_evidence.csv',key='mtf_evidence_'+tf)
