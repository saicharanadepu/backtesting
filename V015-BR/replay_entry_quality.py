"""V019-BR: isolate causal continuation, volume and breakout confirmation gates with measured target."""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
BAR = pd.Timedelta(minutes=5)
GATES = ('none','supertrend','momentum','vwap','rvol','ema_stack','atr_normal','all_momentum_volume','adaptive_confirm')
MODES = ('early','breakdown','retest','displacement','adaptive_entry')
def tr(d):
    return pd.concat([d.high-d.low,(d.high-d.close.shift()).abs(),(d.low-d.close.shift()).abs()],axis=1).max(axis=1)
def supertrend(d,n=10,m=3):
    h,l,c=[d[k].to_numpy() for k in ('high','low','close')]
    t=tr(d).to_numpy(); a=t[:n].mean(); u=b=np.nan; out=np.zeros(len(d),int)
    for i in range(n-1,len(d)):
        if i>=n:a=(a*(n-1)+t[i])/n
        hi=(h[i]+l[i])/2+m*a; lo=(h[i]+l[i])/2-m*a
        if i==n-1:u,b,out[i]=hi,lo,-1;continue
        u=hi if hi<u or c[i-1]>u else u
        b=lo if lo>b or c[i-1]<b else b
        out[i]=(1 if c[i]>u else -1) if out[i-1]==-1 else (-1 if c[i]<b else 1)
    return pd.Series(out,index=d.index)
def read(source,file,index):
    d=pd.read_csv(source/file); d.index=pd.to_datetime(d.pop(index),utc=True)
    if not d.index.is_monotonic_increasing or d.index.has_duplicates:raise ValueError(file+' time order')
    return d
def align(d,t,minutes):
    return d.reindex(t,method='ffill',tolerance=pd.Timedelta(minutes=minutes)-pd.Timedelta(seconds=1))
POLICIES=("control","prior_bearish","volume_expansion","false_break_rejection","combined")
def run(source,out,policy="control"):
    d=read(source,'price_5.csv','timestamp'); c=read(source,'price15.csv','utc_close')
    if not d.index.to_series().diff().dropna().eq(BAR).all():raise ValueError('Missing 5m bars')
    for cf in (d,c):
        if not np.isfinite(cf[['open','high','low','close','volume']]).all().all() or (cf.volume<0).any() or (cf.low<=0).any() or (cf.high<cf[['open','close','low']].max(axis=1)).any() or (cf.low>cf[['open','close','high']].min(axis=1)).any():raise ValueError('Invalid candles')
    if not pd.read_csv(source/'issues.csv').empty:raise ValueError('Archived Phase 1 issues not empty')
    p=pd.read_csv(source/'patterns.csv');p.detected_at=pd.to_datetime(p.detected_at,utc=True);p.start=pd.to_datetime(p.start,utc=True);p.end=pd.to_datetime(p.end,utc=True)
    p=p.loc[p.pattern.eq('Bearish Rectangle')&p.side.eq(-1)&p.detected_at.ge(d.index[0])&p.detected_at.lt(d.index[-1]+BAR)].sort_values('detected_at')
    if p.empty or not p.review_id.is_unique:raise ValueError('Missing or duplicate bearish rectangle detections')
    for tf in (15,60,240):
        times=pd.to_datetime(p[f'timestamp{tf}'],utc=True)
        if (times>p.detected_at).any():raise ValueError('Future Phase 1 context at detection')
    closed=d.index+BAR; a=align(tr(c).rolling(14).mean(),closed,15).to_numpy()
    prior_atr=tr(d).shift().rolling(14).mean().to_numpy()
    hour=c.resample('60min',label='right',closed='right').agg(dict(open='first',high='max',low='min',close='last',volume='sum'))
    hour=hour[c.close.resample('60min',label='right',closed='right').count()==4]
    ctx={tf:read(source,f'bars__{tf}_Q143_quality.csv','timestamp') for tf in (15,60,240)}
    strict=(align(ctx[60].trend,closed,60).eq('bearish')&align(ctx[240].trend,closed,240).eq('bearish')).to_numpy()
    st=align(supertrend(c),closed,15).eq(-1).to_numpy()
    e={n:hour.close.ewm(span=n,adjust=False,min_periods=n).mean() for n in (20,50,200)}
    mom=align((hour.close<e[20])&(hour.close<hour.close.shift(3)),closed,60).eq(True).to_numpy()
    stack=align((hour.close<e[20])&(e[20]<e[50])&(e[50]<e[200]),closed,60).eq(True).to_numpy()
    sess=(c.index-pd.Timedelta(minutes=15)).floor('D')
    v=((c.high+c.low+c.close)/3*c.volume).groupby(sess).cumsum()/c.volume.groupby(sess).cumsum().replace(0,np.nan)
    vwap=align(pd.DataFrame({'below':c.close<v,'session':sess},index=c.index),closed,15)
    vw=(vwap.below.eq(True)&vwap.session.eq(closed.floor('D'))).to_numpy()
    rv=hour.volume/hour.volume.shift().rolling(20).median().replace(0,np.nan)
    rvol=align(rv,closed,60).ge(1.2).to_numpy()
    nat=tr(c).rolling(14).mean()/c.close; rat=nat/nat.shift().rolling(96).median()
    ratio=align(rat,closed,15).to_numpy(); normal=(ratio>=.8)&(ratio<=1.25)
    # Rolling volatility mode changes which confirmations must agree; research thresholds fixed.
    adaptive=np.where(ratio>1.25,st&mom&rvol,np.where(ratio<.8,st&vw,st&mom))
    gates=dict(none=np.ones(len(d),bool),supertrend=st,momentum=mom,vwap=vw,rvol=rvol,ema_stack=stack,atr_normal=normal,all_momentum_volume=mom&vw&rvol,adaptive_confirm=adaptive&np.isfinite(ratio))
    O,H,L,C,V=[d[k].to_numpy() for k in ('open','high','low','close','volume')]
    use_prior=policy in ('prior_bearish','combined')
    use_vol=policy in ('volume_expansion','combined')
    use_false=policy in ('false_break_rejection','combined')
    # Each formation's duration determines its own historical comparison window.
    # Inputs include completed bars only. No period-specific thresholds.
    evidence={}
    for row in p.itertuples():
        left=d.index.searchsorted(row.start);right=d.index.searchsorted(row.end)
        n=right-left; pre=left-n
        if row.end>row.detected_at or n<2 or pre<1:
            evidence[row.review_id]=(False,False,np.nan)
            continue
        prior_trend=ctx[60].trend.asof(row.start)
        prior=prior_trend=='bearish' and C[left-1]<C[pre-1]
        formation=float(np.median(V[left:right])); preceding=float(np.median(V[pre:left]))
        compressed=np.isfinite(formation) and formation>0 and formation<=preceding
        evidence[row.review_id]=(prior,compressed,formation)
    # 1H structural targets and 15m stops only as of completed 5m candle.
    stop_levels=align(ctx[15].protected_level,closed,15).to_numpy()
    lows=align(ctx[60][['major_low_price','minor_low_price']],closed,60).to_numpy()
    results=[]; annually=[]; trade_rows=[]; diagnostics=[]
    for mode in ('breakdown','retest'):
      for name,gate in gates.items():
        if name not in ('none','supertrend','atr_normal','adaptive_confirm'):continue
        candidates=[]; rejected={'direction':0,'confirmation':0,'no_entry':0,'invalid':0,'prior':0,'volume':0,'false_break':0}
        for row in p.itertuples():
          i=d.index.searchsorted(row.detected_at); stop_at=min(d.index.searchsorted(row.detected_at+pd.Timedelta(minutes=750)),len(d)-1)
          if i<1 or i>=len(d)-1:rejected['invalid']+=1;continue
          prior,compressed,formation_vol=evidence[row.review_id]
          if use_prior and not prior:rejected['prior']+=1;continue
          broken=False; chosen=None; attempted=False
          if mode=='early':
            k=i-1; attempted=True
            if strict[k] and gate[k] and C[k]<row.upper:chosen=i
            else:rejected['direction' if not strict[k] else 'confirmation']+=1
          else:
            for k in range(i,stop_at):
              if C[k]>row.upper:break
              if not broken:
                if not (C[k-1]>=row.lower>C[k]):continue
                attempted=True
                if not strict[k]:rejected['direction']+=1;break
                broken=True
                # 1.2x is the inherited RVOL research threshold, not a fitted new value.
                if use_vol and not (compressed and V[k]>=1.2*formation_vol):rejected['volume']+=1;break
                if mode=='retest':continue
                strong=O[k]-C[k]>=prior_atr[k] if np.isfinite(prior_atr[k]) else False
                if mode=='displacement' and not strong:rejected['confirmation']+=1;break
                if mode=='adaptive_entry' and not (strong and gate[k]):continue
                if use_false:
                    q=k+1
                    # Confirm on the next completed 5m bar; entry at subsequent open.
                    if q>=stop_at or not (C[q]<row.lower and C[q]<C[k] and strict[q] and gate[q]):
                        rejected['false_break']+=1;break
                    chosen=q+1
                elif gate[k]:chosen=k+1
                else:rejected['confirmation']+=1
                break
              if not strict[k]:rejected['direction']+=1;break
              if use_false and C[k]>=row.lower:
                rejected['false_break']+=1;break
              if H[k]>=row.lower>C[k]:
                if use_false and not C[k]<O[k]:
                    rejected['false_break']+=1;break
                if gate[k]:chosen=k+1
                else:rejected['confirmation']+=1
                break
          if chosen is None:
            rejected['no_entry']+=1;continue
          j=chosen; stop=row.upper+.25*a[j-1]; candidates.append((j,int(row.review_id),stop,2*row.lower-row.upper))
        for exit_mode in ('fixed_2r','adaptive_structure'):
          equity=10000.; last=-1; trades=[]; skips=0
          for j,rid,stop,measured_target in sorted(candidates):
            if j<=last:skips+=1;continue
            entry=O[j]*(1-.0002); dist=stop-entry
            if not np.isfinite(dist) or dist<=0 or dist/entry>.05 or equity<=0 or not 0<measured_target<entry:skips+=1;continue
            qty=min(equity*.01/dist,equity/entry); target=measured_target; active=stop; end=min(j+149,len(d)-1); reason='timeout' if end==j+149 else 'data_end'; price=C[end]; upgraded=False; worst=0.
            for k in range(j,end+1):
              worst=max(worst,max(0,H[k]-entry)*qty)
              if H[k]>=active:price=max(active,O[k]);reason='stop' if active==stop else 'trail';end=k;break
              if L[k]<=target:price=target;reason='target';end=k;break
              # Updates following a completed bar, for next bar only; same time limit.
              if exit_mode=='adaptive_structure' and strict[k] and mom[k] and C[k]<=entry-dist:
                valid=[x for x in lows[k] if np.isfinite(x) and 0<x<target]
                if valid and not upgraded:target=max(valid);upgraded=True
                proposed=stop_levels[k]+.25*a[k]
                if np.isfinite(proposed) and C[k]<proposed<active:active=proposed
            ep=price*(1+.0002); pnl=qty*(entry-ep-.0005*(entry+ep));equity+=pnl;last=end
            trades.append(dict(review_id=rid,entry_time=d.index[j],exit_bar=d.index[end],entry=entry,stop=stop,exit=ep,pnl=pnl,equity=equity,reason=reason,upgraded=upgraded,adverse_excursion_usdt=worst))
          key=mode+'__'+name+'__'+exit_mode;t=pd.DataFrame(trades,columns=['review_id','entry_time','exit_bar','entry','stop','exit','pnl','equity','reason','upgraded','adverse_excursion_usdt'])
          eq=np.r_[10000,t.equity.to_numpy(dtype=float)];loss=-t.loc[t.pnl<0,'pnl'].sum(); win=t.loc[t.pnl>0,'pnl'].sum()
          results.append(dict(config=key,entry=mode,gate=name,exit=exit_mode,patterns=len(p),qualified=len(candidates),trades=len(t),skips=skips,net_usdt=t.pnl.sum(),win_rate=(t.pnl>0).mean(),profit_factor=win/loss if loss else np.nan,closed_drawdown_pct=100*max(1-eq/np.maximum.accumulate(eq)),upgrades=int(t.upgraded.sum())))
          if not t.empty:
            t.insert(0,'config',key);trade_rows.append(t)
            for year,tt in t.groupby(t.entry_time.dt.year):annually.append(dict(config=key,year=year,trades=len(tt),net_usdt=tt.pnl.sum()))
          diagnostics.append(dict(config=key,**rejected))
    out.mkdir(parents=True,exist_ok=True)
    table=pd.DataFrame(results);table.to_csv(out/'summary.csv',index=False);pd.DataFrame(annually).to_csv(out/'annual.csv',index=False);pd.DataFrame(diagnostics).to_csv(out/'diagnostics.csv',index=False)
    (pd.concat(trade_rows,ignore_index=True) if trade_rows else pd.DataFrame(columns=['config','review_id','entry_time','exit_bar','entry','stop','exit','pnl','equity','reason','upgraded','adverse_excursion_usdt'])).to_csv(out/'trades.csv',index=False)
    print(table.sort_values('net_usdt',ascending=False).head(12).to_string(index=False))
    print('Completed',len(table),'configurations')
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--replay',type=Path,required=True);parser.add_argument('--out',type=Path,required=True);parser.add_argument('--policy',choices=POLICIES,default='control');args=parser.parse_args();run(args.replay,args.out,args.policy)
