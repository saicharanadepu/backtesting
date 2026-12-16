import argparse, zipfile, json
from pathlib import Path
import pandas as pd
import numpy as np

def load_candles(path, stamp):
    d=pd.read_csv(path); d.columns=d.columns.str.lower().str.strip()
    t=d['timestamp']; unit=None
    if pd.api.types.is_numeric_dtype(t): unit='ms' if t.abs().median()>1e11 else 's'
    d['time']=pd.to_datetime(t,unit=unit,utc=True)
    if stamp=='close': d['time']-=pd.Timedelta(minutes=15)
    d=d.set_index('time').sort_index()
    cols=['open','high','low','close']; d[cols]=d[cols].apply(pd.to_numeric,errors='raise')
    if d.index.has_duplicates or not np.isfinite(d[cols]).all().all() or (d[cols]<=0).any().any() or (d.high<d[['open','close','low']].max(axis=1)).any() or (d.low>d[['open','close','high']].min(axis=1)).any(): raise ValueError('Invalid OHLC or duplicate timestamps')
    if not (d.index.to_series().diff().dropna()==pd.Timedelta(minutes=15)).all(): raise ValueError('Expected contiguous 15-minute candles; check gaps and timeframe')
    tr=pd.concat([d.high-d.low,(d.high-d.close.shift()).abs(),(d.low-d.close.shift()).abs()],axis=1).max(axis=1)
    d['atr']=tr.rolling(14,min_periods=14).mean(); return d

def run(d,f,side,mode,rr,buffer,fee,slip,risk,capital,rule=None,exit_rule=None):
    rows=[]; skips=[]; signals=[]; delta=pd.Timedelta(minutes=15)
    for r in f[f.side==side].itertuples():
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
    for j,id,stop,ctx,direction,regime in sorted(signals):
        if j<=last: skips.append((id,'overlapping_trade')); continue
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
        exitp=price*(1-side*slip); pnl=qty*(extra.pop('net_per_unit') if exit_rule is not None else side*(exitp-entry)-fee*(entry+exitp)); equity+=pnl; last=end
        rows.append(dict(review_id=id,side=side,entry_time=d.index[j],exit_bar=d.index[end],entry=entry,stop=stop,target=target,exit=exitp,qty=qty,pnl=pnl,equity=equity,reason=reason,context=ctx,direction=direction,regime=regime,**extra))
    return pd.DataFrame(rows) if rows else pd.DataFrame(rows,columns=['review_id','side','entry_time','exit_bar','entry','stop','target','exit','qty','pnl','equity','reason','context','direction','regime']),pd.DataFrame(skips,columns=['review_id','reason'])

def main():
    p=argparse.ArgumentParser(); p.add_argument('--report',required=True); p.add_argument('--candles',required=True); p.add_argument('--timestamp',choices=['open','close'],required=True); p.add_argument('--out',default='phase301_results'); p.add_argument('--fee-bps',type=float,default=5); p.add_argument('--slippage-bps',type=float,default=2); a=p.parse_args()
    if min(a.fee_bps,a.slippage_bps)<0: p.error('Costs must be nonnegative')
    d=load_candles(a.candles,a.timestamp)
    with zipfile.ZipFile(a.report) as z:
        f=pd.read_csv(z.open('independent_flags.csv')); meta=json.load(z.open('metadata.json'))
    if str(meta['version'])!='2.19': raise ValueError('Expected frozen V2.19 report')
    f['detected_at']=pd.to_datetime(f.detected_at,utc=True); start=pd.Timestamp(meta['start']); end=pd.Timestamp(meta['end']); d=d[d.index<end]; f=f[(f.detected_at>=start)&(f.detected_at<end)]
    if d.index.min()>start or d.index.max()<end-pd.Timedelta(minutes=15): raise ValueError('Candles must cover entire frozen report period')
    out=Path(a.out); out.mkdir(parents=True,exist_ok=True); summary=[]
    for side in [1,-1]:
        for mode in ['early','breakout','retest']:
            for b in [.1,.25,.5]:
                key=f'{side}_{mode}_{b}'; t,s=run(d,f,side,mode,2,b,a.fee_bps/10000,a.slippage_bps/10000,.01,10000); t.to_csv(out/f'{key}_trades.csv',index=False); s.to_csv(out/f'{key}_skips.csv',index=False)
                eq=np.r_[10000,t.equity.to_numpy(dtype=float)]; loss=-t.loc[t.pnl<0,'pnl'].sum(); win=t.loc[t.pnl>0,'pnl'].sum(); summary.append(dict(config=key,trades=len(t),win_rate=(t.pnl>0).mean() if len(t) else None,net_pnl=t.pnl.sum(),profit_factor=win/loss if loss else None,max_drawdown_pct=100*max(1-eq/np.maximum.accumulate(eq)),skipped=len(s)))
    pd.DataFrame(summary).to_csv(out/'summary.csv',index=False); print(pd.DataFrame(summary).to_string(index=False))
if __name__=='__main__': main()
