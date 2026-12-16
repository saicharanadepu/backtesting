import numpy as np
import pandas as pd
def replay(m, b, x, j, end, entry, stop, target, side, policy, fee, slip, trail="none", neckline=None):
    adaptive = trail.split("_") if trail.startswith("bal_") else None
    if adaptive: trail="loss_confirmed" if adaptive[1]=="confirmed" else adaptive[1]
    dist=abs(entry-stop); initial=stop; peak=0.; adverse=0.; remaining=1.; realized=0.; partial=False; partial_fraction=.5; pending=False; ambiguous=0; positive_minutes=0; peak_close=0.; protection_trigger=None; first=b.index[j]; finish=b.index[end]+pd.Timedelta(minutes=15)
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
                realized=partial_fraction*net(c.open); remaining=1-partial_fraction; partial=True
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
                    protection_trigger='profit' if profit and gate!='loss' else 'loss'
                    if trail in ('imb_partial25','imb_partial50'):
                        if not partial:
                            partial_fraction=.25 if trail=='imb_partial25' else .5
                            partial='pending'
                    elif trail in ('imb_be','imb_lock25','imb_lock50','imb_atr'):
                        be_price=entry*(side+fee)/((side-fee)*(1-side*slip))
                        lock_r={'imb_be':0.,'imb_lock25':.25,'imb_lock50':.5}.get(trail,0.)
                        proposed=be_price+side*lock_r*dist/((1-side*fee)*(1-side*slip))
                        if trail=='imb_atr': proposed=c.close-side*1.5*b.atr.iloc[k]
                        if np.isfinite(proposed) and side*(c.close-proposed)>0 and side*(target-proposed)>0:
                            stop=max(stop,proposed) if side==1 else min(stop,proposed)
                    elif trail=='selective_giveback':
                        proposed=entry+side*max(0.,peak_close-.5)*dist
                        if side*(c.close-proposed)>0 and side*(target-proposed)>0:
                            stop=max(stop,proposed) if side==1 else min(stop,proposed)
                    else: pending=True
        # Experimental loss exits, using only completed 15m observations.
        if trail.startswith('loss_') and ts.minute%15==14:
            age=(ts-first).total_seconds()/60+1
            st=bool(x.loss_structure.iloc[k]); mo=bool(x.loss_momentum.iloc[k]); mi=bool(x.loss_micro.iloc[k]); fl=bool(x.loss_flow.iloc[k]); ctx=bool(x.loss_context.iloc[k])
            early=age<=60 and peak_close<.25 and -.9<close_r<=-.25 and st and mo
            confirmed=-.9<close_r<=-.25 and st and mi and fl
            reversal=peak_close>=.5 and close_r<=.15 and peak_close-close_r>=.5 and mi and mo and ctx
            stagnant=age>=180 and peak_close<.25 and close_r<=0 and mo and ctx
            trigger={'loss_early':early,'loss_confirmed':confirmed,'loss_reversal':reversal,'loss_stagnation':stagnant,'loss_combined':early or confirmed or reversal or stagnant}[trail]
            if trigger:
                pending=True; protection_trigger=trail
        # Independent partial protection, only on closed 15m bars.
        if adaptive and ts.minute%15==14 and not partial and not pending:
            _,base,window,threshold,fraction,profit_peak=adaptive
            age=(ts-first).total_seconds()/60+1
            votes=sum(bool(x[col].iloc[k]) for col in ('loss_structure','loss_momentum','loss_flow'))
            early=age<=int(window) and peak_close<.25 and -.9<close_r<=-float(threshold) and votes>=2
            reversal=float(profit_peak)>0 and peak_close>=float(profit_peak) and 0<close_r<=peak_close-.25 and votes>=2 and bool(x.loss_micro.iloc[k])
            if early or reversal:
                partial_fraction=float(fraction); partial='pending'; protection_trigger='balanced_loss' if early else 'balanced_profit'
        if neckline is not None and ts.minute%15==14 and c.close>neckline:
            pending=True; protection_trigger="neckline_reclaim"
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
        # Net-cost stop, activated only on completed minute closes.
        be=entry*(side+fee)/((side-fee)*(1-side*slip))
        candidate=None
        threshold={'be_0.25':.25,'be_0.5':.5,'be_0.75':.75,'be_1.0':1.0}.get(trail)
        if threshold is not None and close_r>=threshold: candidate=be
        if trail=='be_confirmed' and close_r>0 and pending: candidate=be
        if trail in ('lock','adaptive') and close_r>=.5:
            lock=1.25 if close_r>=1.75 else 1.0 if close_r>=1.5 else .5 if close_r>=1 else 0.
            candidate=be+side*lock*dist/((1-side*fee)*(1-side*slip))
        if trail.startswith('giveback_') and peak_close>=.75:
            candidate=be+side*max(0.,peak_close-float(trail.split('_')[1]))*dist/((1-side*fee)*(1-side*slip))
        if ts.minute%15==14 and close_r>=.5:
            if trail in ('atr','adaptive'): candidate=c.close-side*1.5*b.atr.iloc[k] if candidate is None else (max(candidate,c.close-side*1.5*b.atr.iloc[k]) if side==1 else min(candidate,c.close-side*1.5*b.atr.iloc[k]))
            if trail=='structure' and k>=2: candidate=b.low.iloc[k-2:k+1].min() if side==1 else b.high.iloc[k-2:k+1].max()
            if trail=='vwap': candidate=x['trail_vwap'].iloc[k]
        if candidate is not None and np.isfinite(candidate) and side*(c.close-candidate)>0 and side*(target-candidate)>0:
            stop=max(stop,candidate) if side==1 else min(stop,candidate)
        if trail=='partial' and not partial and close_r>=1 and ts+pd.Timedelta(minutes=1)<finish: partial='pending'
        # Partial fill on next minute open is handled at top of next iteration (see below).
        
    else:
        ts=path.index[-1]; price=path.close.iloc[-1]; reason='timeout' if end==j+49 else 'data_end'
    return dict(price=price,reason=reason,end=b.index.searchsorted(ts,side='right')-1,exit_minute=ts,net_per_unit=realized+remaining*net(price),mfe_confirmed_r=peak,mae_confirmed_r=adverse,positive_minutes=positive_minutes,final_stop=stop,partial=partial is True,ambiguous_minutes=ambiguous,protection_trigger=protection_trigger)
