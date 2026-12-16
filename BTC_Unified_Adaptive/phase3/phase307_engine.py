import pandas as pd
import numpy as np
def run(d,f,side,mode,rr,buffer,fee,slip,risk,capital,rule=None,exit_rule=None,progress=lambda n,t,label:None):
    rows=[]; skips=[]; signals=[]; delta=pd.Timedelta(minutes=15)
    subset=f[f.side==side]
    for idx,r in enumerate(subset.itertuples(),1):
        if idx==1 or idx%25==0 or idx==len(subset): progress(idx,len(subset),f"Scanning {r.pattern}")
        det=r.detected_at; i=d.index.searchsorted(det)
        if i==0 or i>=len(d) or d.index[i]!=det: skips.append((r.review_id,'missing_detection')); continue
        # Frozen geometry only; no retrospective break/lifecycle columns used.
        upper,lower=float(r.upper),float(r.lower)
        if not upper>lower: skips.append((r.review_id,'invalid_envelope')); continue
        # Fixed envelope baseline; recompute breakout from candles.
        j=i; found=False; breakout=False
        if mode=='early': found=True
        else:
            for k in range(i,min(i+50,len(d)-1)):
                c=d.iloc[k]; edge=upper if side==1 else lower
                if (side==1 and c.close<lower) or (side==-1 and c.close>upper): break
                if breakout and mode=='retest' and ((side==1 and c.low<=edge<=c.close) or (side==-1 and c.high>=edge>=c.close)):
                    j=k+1; found=True; break
                if (c.close>edge if side==1 else c.close<edge):
                    if mode=='breakout': j=k+1; found=True; break
                    breakout=True
        if not found or j>=len(d): skips.append((r.review_id,'no_entry')); continue
        if rule is not None:
            passed, why = rule(r, j-1)
            if not passed:
                skips.append((r.review_id,why)); continue
        atr=d.atr.iloc[j-1]; stop=lower-buffer*atr if side==1 else upper+buffer*atr
        signals.append((j,r.review_id,stop,r.context_status,r.context_direction,r.context_regime))
    last=-1; equity=capital
    for idx,(j,id,stop,ctx,direction,regime) in enumerate(sorted(signals),1):
        if idx==1 or idx%10==0 or idx==len(signals): progress(idx,len(signals),f"Replaying trade candidates ({len(rows)} completed)")
        
        entry=d.open.iloc[j]*(1+side*slip); dist=side*(entry-stop)
        if not np.isfinite(dist) or dist<=0 or dist/entry>0.05 or equity<=0: skips.append((id,'invalid_or_wide_stop')); continue
        qty=min(equity*risk/dist,equity/entry); target=entry+side*rr*dist
        end=min(j+49,len(d)-1); reason='timeout' if end==j+49 else 'data_end'; price=d.close.iloc[end]
        for k in range(j,end+1):
            c=d.iloc[k]; hitstop=c.low<=stop if side==1 else c.high>=stop; hittarget=c.high>=target if side==1 else c.low<=target
            if hitstop: price=min(stop,c.open) if side==1 else max(stop,c.open); reason='stop'; end=k; break
            if hittarget: price=target; reason='target'; end=k; break
        extra={}
        if exit_rule is not None:
            extra=exit_rule(j,min(j+49,len(d)-1),entry,stop,target,side)
            price=extra.pop('price'); reason=extra.pop('reason'); end=extra.pop('end')
        exitp=price*(1-side*slip); pnl=qty*(extra.pop('net_per_unit') if exit_rule is not None else side*(exitp-entry)-fee*(entry+exitp)); last=end
        rows.append(dict(review_id=id,side=side,entry_time=d.index[j],exit_bar=d.index[end],entry=entry,stop=stop,target=target,exit=exitp,qty=qty,pnl=pnl,equity=equity,reason=reason,context=ctx,direction=direction,regime=regime,**extra))
    return pd.DataFrame(rows) if rows else pd.DataFrame(rows,columns=['review_id','side','entry_time','exit_bar','entry','stop','target','exit','qty','pnl','equity','reason','context','direction','regime']),pd.DataFrame(skips,columns=['review_id','reason'])


def candidates(z):
    d=pd.read_csv(z.open('candidates.csv')); f=pd.read_csv(z.open('independent_flags.csv'))
    coverage=d.groupby('pattern').size().rename('recognition_rows').reset_index()
    # Flag challenger stays exact; other patterns use existing supported frozen boundaries.
    q=d[~d.pattern.str.contains('Flag Continuation') & d.boundary_supported_218.eq(True)].copy()
    q['upper']=q.upper_218.fillna(q.structural_upper).fillna(q.envelope_upper)
    q['lower']=q.lower_218.fillna(q.structural_lower).fillna(q.envelope_lower)
    q=q[np.isfinite(q.upper)&np.isfinite(q.lower)&(q.upper>q.lower)]
    q['review_id']=['legacy_'+str(i) for i in q.index]
    neutral=q[q.side.eq(0)].copy(); neutral['side']=1; neutral['review_id']+='B'
    q.loc[q.side.eq(0),'side']=-1
    cols=['pattern','review_id','side','detected_at','upper','lower','context_status','context_direction','context_regime']
    f=pd.concat([f[cols],q[cols],neutral[cols]],ignore_index=True)
    f.detected_at=pd.to_datetime(f.detected_at,utc=True)
    f=f.drop_duplicates(['pattern','side','detected_at','upper','lower'])
    coverage=coverage.merge(f.groupby('pattern').size().rename('eligible_directional_candidates'),on='pattern',how='left').fillna(0)
    coverage['status']=np.where(coverage.eligible_directional_candidates>0,'experimental_fixed_boundary','unsupported')
    return f,coverage

def reports(t,sk,coverage,m,audit,fee,slip,progress=lambda n,t,label:None):
    # IDs map is attached by execute; replay is independent of quantity.
    summaries=[]; ledgers=[]; blocked=[]
    def select(g,scope,portfolio):
        progress(len(summaries),2*(1+3*len(coverage)),f"Portfolio {portfolio}: {scope}")
        last=None; equity=10000.; compound=100.; peak=100.; dd=0.; fixed_total=0.
        rows=[]
        for r in g.sort_values(['entry_time','review_id','config']).itertuples():
            if last is not None and r.entry_time<=last:
                blocked.append(dict(scope=scope,portfolio=portfolio,review_id=r.review_id,reason='overlap')); continue
            last=r.exit_bar
            if equity<=0: break
            unit=r.pnl/r.qty; qty=min(equity*.01/abs(r.entry-r.stop),equity/r.entry); pnl=qty*unit; equity+=pnl
            # Conservative liquidation stress: assumed 0.5% maintenance, full position until exit.
            # Not exchange liquidation: no mark price, funding, tier or partial-fill path.
            path=m.loc[r.entry_time:r.exit_minute]; threshold=r.entry*(1-r.side*(.1-.005))
            extreme=path.low.min() if r.side==1 else path.high.max()
            stress=bool(r.side*(extreme-threshold)<=0)
            ret=unit/r.entry*10
            fixed_pnl=-100. if stress else max(-100.,100*ret)
            cp=0. if compound<=0 else (-compound if stress else max(-compound,compound*ret))
            active_compound=compound>0; compound+=cp; fixed_total+=fixed_pnl; peak=max(peak,compound); dd=max(dd,1-compound/peak)
            row=r._asdict(); row.update(scope=scope,portfolio=portfolio,pnl=pnl,qty=qty,equity=equity,fixed_100_pnl=fixed_pnl,compound_pnl=cp,compound_balance=compound,liquidation_stress=stress,compound_executed=active_compound); rows.append(row)
        d=pd.DataFrame(rows,columns=list(dict.fromkeys(list(g.columns)+["equity","scope","portfolio","fixed_100_pnl","compound_pnl","compound_balance","liquidation_stress","compound_executed"]))) ; ledgers.extend(rows)
        v=d.pnl if len(d) else pd.Series(dtype=float); wins=v[v>0]; losses=v[v<0]; eq=np.r_[10000,d.equity if len(d) else []]
        summaries.append(dict(scope=scope,portfolio=portfolio,trades=len(d),wins=len(wins),losses=len(losses),win_rate_pct=100*len(wins)/len(d) if len(d) else np.nan,net_pnl=v.sum(),gross_winning_net_pnl=wins.sum(),gross_losing_net_pnl=losses.sum(),average_win=wins.mean(),average_loss=losses.mean(),profit_factor=wins.sum()/-losses.sum() if len(losses) else np.nan,drawdown_pct=100*max(1-eq/np.maximum.accumulate(eq)),fixed_100_net_pnl=fixed_total,fixed_100_wins=int(d.fixed_100_pnl.gt(0).sum()) if len(d) else 0,fixed_100_losses=int(d.fixed_100_pnl.lt(0).sum()) if len(d) else 0,compound_trades=int(d.compound_executed.sum()) if len(d) else 0,fixed_100_winning_pnl=d.fixed_100_pnl.clip(lower=0).sum() if len(d) else 0,fixed_100_losing_pnl=d.fixed_100_pnl.clip(upper=0).sum() if len(d) else 0,compound_final_balance=compound,compound_drawdown_pct=100*dd,liquidation_stress_count=int(d.liquidation_stress.sum()) if len(d) else 0))
    for name in ('balanced','win_rate'):
        g=t[t.config.str.contains('frozen_double_top_30815|imb_cvd|imb_regime_'+('5m' if name=='balanced' else 'momentum'))]
        select(g,'ALL',name)
        for pattern in coverage.pattern:
            select(g[g.pattern.eq(pattern)],pattern,name)
            for side in (1,-1): select(g[g.pattern.eq(pattern)&g.side.eq(side)],pattern+(' / BUY' if side==1 else ' / SELL'),name)
    return pd.DataFrame(summaries),pd.DataFrame(ledgers),sk,pd.DataFrame(blocked),coverage,audit
