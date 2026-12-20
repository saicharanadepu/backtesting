"""R010 exit-only comparison on frozen R008 signals; research, not deployment."""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
from rectangle_trade_replay import Config,load,features,candidates

def tighten_stop(side,stop,entry,risk,close,atr,max_close,mode):
    """Compute new stop after closed candle; effective only on next bar."""
    move=side*(max_close-entry)/risk
    desired=stop
    if move>=1:desired=max(desired,entry) if side==1 else min(desired,entry)
    if move>=1.5:
        lock=entry+side*.5*risk
        desired=max(desired,lock) if side==1 else min(desired,lock)
        if mode in ('adaptive','adaptive_momentum') and np.isfinite(atr) and atr>0:
            # Trail from best favorable closed price using current prior-known volatility.
            # Do not place a new stop beyond the decision close; ratchet only.
            candidate=max_close-side*2*atr
            if side*(close-candidate)>0:
                desired=max(desired,candidate) if side==1 else min(desired,candidate)
    return desired

def execute_trailing(x,signals,eligible,cfg,mode):
    trades=[];rows=[]
    for key,n in sorted(eligible.items()):
        stage,maturity,model=key
        g=signals[(signals.stage==stage)&(signals.maturity==maturity)&(signals.model==model)].sort_values('entry_index') if not signals.empty else signals
        equity=cfg.starting_equity;highwater=equity;maxdd=0.;last_exit=-1;skip=bad=0;pnls=[]
        for s in g.itertuples():
            i=s.entry_index;side=s.side
            if i<=last_exit:skip+=1;continue
            q=x.iloc[i];entry=q.open*(1+side*cfg.slip);risk=side*(entry-s.stop)
            if risk<=0 or equity<=0:bad+=1;continue
            target=entry+side*cfg.reward_risk*risk
            if s.stage in ('early','fakeout') and ((side==1 and target>s.upper) or (side==-1 and target<s.lower)):bad+=1;continue
            qty=min(cfg.risk_usdt/risk,equity*cfg.leverage_cap/entry)
            if qty<=0:bad+=1;continue
            stop=s.stop;best=entry;trail_updates=0;exit_price=None;reason='end';j=len(x)-1;pending_momentum_exit=False
            for j in range(i,len(x)):
                bar=x.iloc[j]
                if side*(bar.open-stop)<=0:exit_price=bar.open;reason='trail_stop' if stop!=s.stop else 'stop';break
                if side*(bar.open-target)>=0:exit_price=target;reason='target';break
                if pending_momentum_exit:exit_price=bar.open;reason='momentum_exit';break
                hit_stop=bar.low<=stop if side==1 else bar.high>=stop
                hit_target=bar.high>=target if side==1 else bar.low<=target
                if hit_stop:exit_price=stop;reason='trail_stop' if stop!=s.stop else 'stop';break
                if hit_target:exit_price=target;reason='target';break
                # Closed-bar information only. No same-candle application of new stop.
                if side*(bar.close-best)>0:best=bar.close
                if mode!='fixed':
                    new=tighten_stop(side,stop,entry,risk,bar.close,bar.atr,best,mode)
                    if new!=stop:trail_updates+=1;stop=new
                    if mode=='adaptive_momentum' and j>i and side*(best-entry)>=risk and side*(bar.close-entry)>entry*2*(cfg.fee+cfg.slip) and np.isfinite(bar.atr):
                        prev=x.iloc[j-1];broken=bar.close<prev.low if side==1 else bar.close>prev.high
                        if broken and side*(bar.close-bar.open)<=-.5*bar.atr:pending_momentum_exit=True
            if exit_price is None:exit_price=x.close.iloc[-1]
            exit_price*=1-side*cfg.slip
            pnl=side*(exit_price-entry)*qty-cfg.fee*qty*(entry+exit_price)
            equity+=pnl;highwater=max(highwater,equity);maxdd=max(maxdd,(highwater-equity)/highwater);last_exit=j;pnls.append(pnl)
            trades.append(dict(mode=mode,stage=stage,maturity=maturity,model=model,rectangle_id=s.rectangle_id,side=side,
              entry_at=x.index[i]-pd.Timedelta(minutes=5),exit_bar_close=x.index[j],net_usdt=pnl,reason=reason,trail_updates=trail_updates,
              max_close_R=side*(best-entry)/risk,initial_stop=s.stop,final_stop=stop))
        wins=[p for p in pnls if p>0];losses=[p for p in pnls if p<0]
        rows.append(dict(mode=mode,stage=stage,maturity=maturity,model=model,eligible_events=n,trades=len(pnls),wins=len(wins),losses=len(losses),
            win_rate_pct=100*len(wins)/len(pnls) if pnls else None,net_usdt=sum(pnls),profit_factor=sum(wins)/-sum(losses) if losses else None,
            closed_drawdown_pct=100*maxdd,overlap_skips=skip,invalid_risk_skips=bad))
    return pd.DataFrame(rows),pd.DataFrame(trades)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('report',type=Path);p.add_argument('events',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    b,e,ctx=load(a.report,a.events);cfg=Config();x=features(b,ctx);s,n=candidates(x,e,cfg)
    outputs=[execute_trailing(x,s,n,cfg,m) for m in ('fixed','frozen_step','adaptive','adaptive_momentum')]
    summary=pd.concat([o[0] for o in outputs],ignore_index=True);trades=pd.concat([o[1] for o in outputs],ignore_index=True)
    a.out.mkdir(parents=True,exist_ok=False);summary.to_csv(a.out/'summary.csv',index=False);trades.to_csv(a.out/'trades.csv',index=False)
    print(summary[summary.trades>0].to_string(index=False))
