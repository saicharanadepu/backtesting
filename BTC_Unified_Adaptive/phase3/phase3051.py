"""Exit experiments. Stop updates use completed bars and apply to subsequent bars."""
import numpy as np
import pandas as pd
from phase303 import features, make_rule
from phase301 import run

POLICIES=('minute_fixed',)+tuple(f'{gate}:{rule}' for gate in ('profit','loss','both') for rule in ('structure','body','volume','combined'))

def replay(m, b, x, j, end, entry, stop, target, side, policy, fee, slip):
    dist=abs(entry-stop); initial=stop; peak=0.; adverse=0.; remaining=1.; realized=0.; partial=False; pending=False; ambiguous=0; positive_minutes=0; peak_close=0.; protection_trigger=None; first=b.index[j]; finish=b.index[end]+pd.Timedelta(minutes=15)
    path=m.iloc[m.index.searchsorted(first):m.index.searchsorted(finish)]
    if len(path)!=(end-j+1)*15: raise ValueError('Incomplete minute replay')
    def net(p):
        p=p*(1-side*slip); return side*(p-entry)-fee*(entry+p)
    for ts,c in path.iterrows():
        k=b.index.searchsorted(ts,side='right')-1
        if pending and side*(c.open-stop)>0 and side*(target-c.open)>0:
            price=c.open; reason='signal_exit'; break
        if partial=='pending':
            if side*(c.open-stop)>0 and side*(target-c.open)>0:
                realized=.5*net(c.open); remaining=.5; partial=True
            else: partial=False
        hitstop=c.low<=stop if side==1 else c.high>=stop
        hittarget=c.high>=target if side==1 else c.low<=target
        if hitstop:
            ambiguous+=int(hittarget); price=min(stop,c.open) if side==1 else max(stop,c.open); reason='stop' if stop==initial else 'trailed_stop'; break
        if hittarget:
            price=target; reason='target'; break
        favorable=side*((c.high if side==1 else c.low)-entry)/dist
        unfavorable=side*(entry-(c.low if side==1 else c.high))/dist
        peak=max(peak,favorable); adverse=max(adverse,unfavorable); positive_minutes+=int(side*(c.close-entry)>0)
        close_r=side*(c.close-entry)/dist
        peak_close=max(peak_close,close_r)
        if ':' in policy and ts.minute%15==14:
            gate,rule=policy.split(':')
            profit=peak_close>=.5 and close_r>0 and peak_close-close_r>=.25
            loss=close_r<=-.25 and close_r>-.9
            if (gate in ('profit','both') and profit) or (gate in ('loss','both') and loss):
                structure=bool(x[f'structure_break_{side}'].iloc[k])
                body=bool(x[f'opposing_body_{side}'].iloc[k])
                volume=bool(x[f'volume_pressure_{side}'].iloc[k])
                momentum=bool(side*x.momentum.iloc[k]<0)
                if {'structure':structure,'body':body,'volume':volume,'combined':structure and (body or volume) and momentum}[rule]:
                    pending=True; protection_trigger='profit' if profit and gate!='loss' else 'loss'
        # Conservative: activation based on completed minute close, never its high/low.
        lock=None
        threshold={'be_05':.5,'be_075':.75,'be_1':1.}.get(policy)
        if threshold is not None and close_r>=threshold: lock=0.
        if policy in ('profit_lock','combined'):
            if close_r>=1.5: lock=.75
            elif close_r>=1: lock=.25
        if lock is not None:
            candidate=entry+side*lock*dist
            # Break-even here is price break-even, not net of costs.
            stop=max(stop,candidate) if side==1 else min(stop,candidate)
        if policy=='partial_1r' and not partial and close_r>=1:
            # Execute at next minute open, not the observed close.
            nxt=ts+pd.Timedelta(minutes=1)
            if nxt<finish:
                # Schedule separately so stop/target precedence at next open is handled conservatively.
                partial='pending'
        if ts.minute%15==14 and close_r>0:
            if policy in ('atr_trail','combined') and close_r>=.5:
                candidate=c.close-side*1.5*b.atr.iloc[k]
                if np.isfinite(candidate): stop=max(stop,candidate) if side==1 else min(stop,candidate)
            if policy=='structure_trail' and close_r>=.5 and k>=2:
                w=b.iloc[k-2:k+1]; candidate=w.low.min() if side==1 else w.high.max()
                stop=max(stop,candidate) if side==1 else min(stop,candidate)
            if policy=='rsi_exit' and side*x.slope.iloc[k]<0: pending=True
            if policy=='momentum_exit' and side*x.momentum.iloc[k]<0: pending=True
        # Partial fill on next minute open is handled at top of next iteration (see below).
        
    else:
        ts=path.index[-1]; price=path.close.iloc[-1]; reason='timeout' if end==j+49 else 'data_end'
    return dict(price=price,reason=reason,end=b.index.searchsorted(ts,side='right')-1,exit_minute=ts,net_per_unit=realized+remaining*net(price),mfe_confirmed_r=peak,mae_confirmed_r=adverse,positive_minutes=positive_minutes,final_stop=stop,partial=partial is True,ambiguous_minutes=ambiguous,protection_trigger=protection_trigger)

def execute(data,report,start,end,fee,slip,progress=lambda n,t:None):
    import zipfile,json
    from phase2_recognition import bars15
    with zipfile.ZipFile(report) as z:
        meta=json.loads(z.read('metadata.json')); f=pd.read_csv(z.open('independent_flags.csv'))
    if meta['version']!='2.19' or pd.Timestamp(meta['start'])!=start or pd.Timestamp(meta['end'])!=end: raise ValueError('Frozen report dates must match')
    f.detected_at=pd.to_datetime(f.detected_at,utc=True)
    b=bars15(data,int(start.timestamp()),int(end.timestamp())); b.index-=pd.Timedelta(minutes=15)
    b['atr']=pd.concat([b.high-b.low,(b.high-b.close.shift()).abs(),(b.low-b.close.shift()).abs()],axis=1).max(axis=1).rolling(14).mean()
    from phase305 import signals
    v=data[['timestamp','volume']].copy(); v.index=pd.to_datetime(v.timestamp,unit='s',utc=True); b['volume']=v.volume.resample('15min').sum().reindex(b.index)
    if b.volume.isna().any() or not np.isfinite(b.volume).all(): raise ValueError('Invalid volume')
    x=signals(b); m=data[['timestamp','open','high','low','close']].copy(); m.index=pd.to_datetime(m.pop('timestamp'),unit='s',utc=True); m=m.sort_index()
    rows=[]; trades=[]; skips=[]; comparisons=[]; total=26
    for side in (1,-1):
        control=None
        for policy in POLICIES:
            callback=None if policy=='legacy_fixed' else lambda j,e,en,st,ta,sd: replay(m,b,x,j,e,en,st,ta,sd,policy,fee/10000,slip/10000)
            t,s=run(b,f,side,'breakout',2,.5,fee/10000,slip/10000,.01,10000,make_rule(x,'rsi_slope',True),exit_rule=callback)
            key=f'{side}:{policy}'; t['config']=key; s['config']=key; trades.append(t); skips.append(s)
            eq=np.r_[10000,t.equity.to_numpy(float)]; loss=-t.loc[t.pnl<0,'pnl'].sum(); resolved=t.reason.isin(['target','stop','trailed_stop']).sum()
            rows.append(dict(config=key,policy=policy,side=side,trades=len(t),resolved=resolved,win_rate_pct=100*(t.pnl>0).mean(),net_pnl=t.pnl.sum(),expectancy=t.pnl.mean(),profit_factor=t.loc[t.pnl>0,'pnl'].sum()/loss if loss else np.nan,drawdown_pct=100*max(1-eq/np.maximum.accumulate(eq)),screen='INSUFFICIENT' if resolved<500 else 'REVIEW'))
            if policy=='minute_fixed': control=t[['review_id','entry_time','pnl','reason','qty']].copy()
            elif control is not None:
                q=control.merge(t[['review_id','entry_time','pnl','reason','qty']],on=['review_id','entry_time'],how='outer',suffixes=('_control','_test'),indicator=True)
                q['delta_per_unit']=q.pnl_test/q.qty_test-q.pnl_control/q.qty_control
                q['outcome']=np.select([q._merge.eq('left_only'),q._merge.eq('right_only'),(q.pnl_control<0)&(q.pnl_test>=0),(q.pnl_control>0)&(q.delta_per_unit<0)],['control_only','test_only','recovered_loss','reduced_winner'],default='other'); q['config']=key; comparisons.append(q)
            progress(len(rows),total)
    return pd.DataFrame(rows),pd.concat(trades,ignore_index=True),pd.concat(skips,ignore_index=True),pd.concat(comparisons,ignore_index=True)
