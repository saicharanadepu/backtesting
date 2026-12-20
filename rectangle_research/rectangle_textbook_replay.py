"""R009 textbook measured-move and frozen-filter replay; no broker or live execution."""
from pathlib import Path
from dataclasses import dataclass
import argparse
import ast
import sys
import numpy as np
import pandas as pd

@dataclass(frozen=True)
class Config:
    starting_equity:float=10000.
    risk_usdt:float=100.
    leverage_cap:float=10.
    reward_risk:float=2.
    fee:float=.0005
    slip:float=.0002
    atr_buffer:float=.25
    min_rv:float=1.2
    min_body_atr:float=.2

def load(report,events):
    b=pd.read_csv(report/'price_5.csv',parse_dates=['timestamp']).set_index('timestamp')
    b.index=b.index+pd.Timedelta(minutes=5) # source timestamps are opens; index is close
    if not b.index.is_unique or not b.index.to_series().diff().dropna().eq(pd.Timedelta(minutes=5)).all():raise ValueError('5m candles not continuous')
    if not np.isfinite(b.to_numpy()).all() or (b.volume<0).any() or (b.high<b[['open','close','low']].max(axis=1)).any() or (b.low>b[['open','close','high']].min(axis=1)).any():raise ValueError('Invalid OHLCV')
    e=pd.read_csv(events,parse_dates=['at'])
    p=[pd.read_csv(report/f'bars__{i}_Q143_quality.csv',usecols=['timestamp','trend'],parse_dates=['timestamp']).set_index('timestamp') for i in (60,240)]
    for q in p:
        if not q.index.is_monotonic_increasing or not q.index.is_unique:raise ValueError('Invalid context index')
    return b,e,p

def features(b,p,report,engine):
    x=b.copy();prev=x.close.shift()
    x['atr']=pd.concat([x.high-x.low,(x.high-prev).abs(),(x.low-prev).abs()],axis=1).max(axis=1).ewm(span=14,min_periods=14,adjust=False).mean().shift()
    x['rv']=x.volume/x.volume.shift(1).rolling(20).median().replace(0,np.nan)
    day=(x.index-pd.Timedelta(nanoseconds=1)).floor('D')
    x['vwap']=(((x.high+x.low+x.close)/3)*x.volume).groupby(day).cumsum()/x.volume.groupby(day).cumsum().replace(0,np.nan)
    for tf,q in zip((60,240),p):
        x[f'trend{tf}']=q.trend.reindex(x.index,method='ffill')
    # Reuse the exact frozen Supertrend function without executing the old runner.
    src=(engine/'replay.py').read_text()
    node=next(n for n in ast.parse(src).body if isinstance(n,ast.FunctionDef) and n.name=='supertrend')
    scope={'np':np,'pd':pd}
    exec(compile(ast.Module(body=[node],type_ignores=[]),str(engine/'replay.py'),'exec'),scope)
    chart=pd.read_csv(report/'price15.csv',parse_dates=['utc_close']).set_index('utc_close')
    x['st15']=scope['supertrend'](chart).reindex(x.index,method='ffill')
    # Include frozen warmup through completed 15m bars, as in old research engine.
    hour=chart.resample('60min',label='right',closed='right').agg({'open':'first','high':'max','low':'min','close':'last','volume':'sum'})
    hour=hour.loc[chart.close.resample('60min',label='right',closed='right').count()==4]
    mom=pd.DataFrame({'c':hour.close,'ema20':hour.close.ewm(span=20,adjust=False,min_periods=20).mean(),'close3':hour.close.shift(3),
                      'rv60':hour.volume/hour.volume.shift(1).rolling(20,min_periods=20).median().replace(0,np.nan)})
    for col in mom:x[col]=mom[col].reindex(x.index,method='ffill')
    session=(chart.index-pd.Timedelta(minutes=15)).floor('D')
    vw=((chart.high+chart.low+chart.close)/3*chart.volume).groupby(session).cumsum()/chart.volume.groupby(session).cumsum().replace(0,np.nan)
    x['vwap15']=vw.reindex(x.index,method='ffill')
    x['close15']=chart.close.reindex(x.index,method='ffill')
    x['session15']=pd.Series(session,index=chart.index).reindex(x.index,method='ffill')
    x['session5']=x.index.floor('D')
    return x

def signal(q,side,stage,lower,upper,model,cfg):
    d='bullish' if side==1 else 'bearish';opposite='bearish' if side==1 else 'bullish'
    if q.trend60!=d or q.trend240 not in (d,'sideways','transitional'):return False
    if not np.isfinite(q.atr) or q.atr<=0:return False
    if side*(q.close-q.open)<=0:return False
    if stage=='early':
        level=lower if side==1 else upper
        touch=q.low<=level+cfg.atr_buffer*q.atr if side==1 else q.high>=level-cfg.atr_buffer*q.atr
        if not touch or not lower<q.close<upper:return False
    elif stage=='fakeout':
        if not lower<q.close<upper:return False
    else:
        level=upper if side==1 else lower
        if side*(q.close-level)<=0:return False
    if model in ('st','st_all') and q.st15!=side:return False
    if model=='st_all':
        from upgrade_qualification import momentum_ok
        from volume_confirmation import vwap_ok,rvol_ok
        if not (momentum_ok(side,q.c,q.ema20,q.close3) and vwap_ok(side,q.close15,q.vwap15,q.session15==q.session5) and rvol_ok(q.rv60)):return False
    return True

def candidates(x,e,cfg):
    result=[];eligible={}
    def add(r,stage,start,end,side=None):
        maturity=r.maturity
        for model in ('textbook','st','st_all'):
            k=(stage,maturity,model);eligible[k]=eligible.get(k,0)+1
            # Signal is closed after event, strictly before any later lifecycle event.
            lo=x.index.searchsorted(start,side='right');hi=x.index.searchsorted(end,side='left') if end is not None else (len(x) if stage in ('early','breakout') else min(lo+1,len(x)))
            for i in range(lo,min(hi,len(x)-1)):
                q=x.iloc[i]
                if stage in ('breakout','retest') and side*(q.close-(r.upper if side==1 else r.lower))<=0:break
                if stage in ('early','fakeout') and not r.lower<=q.close<=r.upper:break
                choices=(side,) if side else (1,-1)
                for d in choices:
                    if signal(q,d,stage,r.lower,r.upper,model,cfg):
                        boundary=(r.lower if d==1 else r.upper) if stage in ('early','fakeout') else (r.upper if d==1 else r.lower)
                        stop=min(boundary,q.low)-cfg.atr_buffer*q.atr if d==1 else max(boundary,q.high)+cfg.atr_buffer*q.atr
                        result.append(dict(rectangle_id=r.rectangle_id,stage=stage,maturity=maturity,model=model,side=d,
                            decision=x.index[i],entry_index=i+1,stop=stop,lower=r.lower,upper=r.upper))
                        break
                else:continue
                break
    for rid,g in e.groupby('rectangle_id',sort=False):
        rows=list(g.sort_values('at').itertuples())
        for i,r in enumerate(rows):
            end=rows[i+1].at if i+1<len(rows) else None
            if r.event=='breakout':add(r,'breakout',r.at,end,r.side)
            elif r.event=='retest':add(r,'retest',r.at,None,r.side)

    return pd.DataFrame(result),eligible

def execute(x,signals,eligible,cfg):
    trades=[];rows=[]
    for key,n in sorted(eligible.items()):
        stage,maturity,model=key
        g=signals[(signals.stage==stage)&(signals.maturity==maturity)&(signals.model==model)].sort_values('entry_index') if not signals.empty else signals
        equity=cfg.starting_equity;highwater=equity;maxdd=0.;last_exit=-1;skipped=0;bad=0;pnls=[]
        for s in g.itertuples():
            i=s.entry_index;side=s.side
            if i<=last_exit:skipped+=1;continue
            q=x.iloc[i];entry=q.open*(1+side*cfg.slip)
            risk=side*(entry-s.stop)
            if risk<=0 or equity<=0:bad+=1;continue
            target=(s.upper if side==1 else s.lower)+side*(s.upper-s.lower)
            if side*(target-entry)<cfg.reward_risk*risk:bad+=1;continue
            if s.stage in ('early','fakeout') and ((side==1 and target>s.upper) or (side==-1 and target<s.lower)):bad+=1;continue
            qty=min(cfg.risk_usdt/risk,equity*cfg.leverage_cap/entry)
            if qty<=0:bad+=1;continue
            exit_price=None;reason='end';j=len(x)-1
            for j in range(i,len(x)):
                bar=x.iloc[j]
                # Opening gap is honored; if both levels hit, pessimistically choose stop.
                if side*(bar.open-s.stop)<=0:exit_price=bar.open;reason='stop';break
                if side*(bar.open-target)>=0:exit_price=target;reason='target';break
                hit_stop=bar.low<=s.stop if side==1 else bar.high>=s.stop
                hit_target=bar.high>=target if side==1 else bar.low<=target
                if hit_stop:exit_price=s.stop;reason='stop';break
                if hit_target:exit_price=target;reason='target';break
            if exit_price is None:exit_price=x.close.iloc[-1]
            exit_price*=1-side*cfg.slip
            pnl=side*(exit_price-entry)*qty-cfg.fee*qty*(entry+exit_price)
            equity+=pnl;highwater=max(highwater,equity);maxdd=max(maxdd,(highwater-equity)/highwater);last_exit=j;pnls.append(pnl)
            trades.append(dict(stage=stage,maturity=maturity,model=model,rectangle_id=s.rectangle_id,side=side,decision=s.decision,
              entry_at=x.index[i]-pd.Timedelta(minutes=5),exit_bar_close=x.index[j],entry=entry,stop=s.stop,target=target,exit=exit_price,quantity=qty,net_usdt=pnl,reason=reason,equity=equity))
        wins=[p for p in pnls if p>0];losses=[p for p in pnls if p<0]
        rows.append(dict(stage=stage,maturity=maturity,model=model,eligible_events=n,signals=len(g),trades=len(pnls),wins=len(wins),losses=len(losses),
            win_rate_pct=100*len(wins)/len(pnls) if pnls else None,net_usdt=sum(pnls),profit_factor=sum(wins)/-sum(losses) if losses else None,
            closed_drawdown_pct=100*maxdd,overlap_skips=skipped,invalid_risk_skips=bad))
    return pd.DataFrame(rows),pd.DataFrame(trades)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('report',type=Path);p.add_argument('events',type=Path);p.add_argument('out',type=Path);p.add_argument('--engine',type=Path,required=True);a=p.parse_args()
    sys.path.insert(0,str(a.engine.resolve()))
    b,e,ctx=load(a.report,a.events);cfg=Config();x=features(b,ctx,a.report,a.engine)
    s,n=candidates(x,e,cfg);r,t=execute(x,s,n,cfg)
    a.out.mkdir(exist_ok=False,parents=True);r.to_csv(a.out/'summary.csv',index=False);t.to_csv(a.out/'trades.csv',index=False);s.to_csv(a.out/'signals.csv',index=False)
    print(r.to_string(index=False))
if __name__=='__main__':main()
