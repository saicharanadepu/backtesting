"""Independent causal Double Top discovery and fixed-entry/exit research."""
import numpy as np
import pandas as pd
from phase2_recognition import bars15

def execute(data,start,end,progress=lambda n,t,label:None):
    b=bars15(data,int(start.timestamp()),int(end.timestamp()))
    b['atr']=pd.concat([b.high-b.low,(b.high-b.close.shift()).abs(),(b.low-b.close.shift()).abs()],axis=1).max(axis=1).rolling(14).mean()
    b['ema']=b.close.ewm(span=50,adjust=False).mean()
    m=data.set_index(pd.to_datetime(data.timestamp,unit='s',utc=True)).sort_index()
    peaks=[]; reviews=[]; active=[]; trades=[]; coverage=[]
    for i in range(5,len(b)):
        c=b.iloc[i]; ts=b.index[i]; a=c.atr
        if i%500==0: progress(i,len(b),'Continuous discovery')
        if not np.isfinite(a) or a<=0: continue
        regime='uptrend' if c.close>c.ema and c.ema>b.ema.iloc[i-5] else 'downtrend' if c.close<c.ema and c.ema<b.ema.iloc[i-5] else 'sideways'
        if start<ts<=end: coverage.append(dict(time=ts,regime=regime,atr=a))
        for r in active[:]:
            if c.close>r['upper']+.25*r['atr']: r['status']='invalidated'; active.remove(r)
            elif i-r['det_i']>50: r['status']='expired'; active.remove(r)
            elif r['break_i'] is None and c.close<r['neckline']: r['break_i']=i; r['breakout_at']=ts; r['status']='breakout'
            elif r['break_i'] is not None and i>r['break_i'] and c.high>=r['neckline'] and c.close<r['neckline']:
                r['retest_i']=i; r['retest_at']=ts; r['status']='retest'; active.remove(r)
        p=i-2
        if b.high.iloc[p]!=b.high.iloc[p-2:p+3].max() or b.high.iloc[p]==b.high.iloc[p-1]: continue
        for q in reversed(peaks):
            if p-q>80: break
            if p-q<5: continue
            top=max(b.high.iloc[q],b.high.iloc[p]); neck=b.low.iloc[q+1:p].min(); depth=min(b.high.iloc[q],b.high.iloc[p])-neck
            if abs(b.high.iloc[q]-b.high.iloc[p])>a or depth<1.5*a: continue
            prior=b.close.iloc[max(0,q-12)]; trend=b.high.iloc[q]-prior>=2*a
            if not(start<ts<=end): break
            r=dict(review_id=f'DT{len(reviews)+1}',first_peak=b.index[q],second_peak=b.index[p],detected_at=ts,det_i=i,upper=top,neckline=neck,atr=a,regime=regime,prior_rise=trend,status='developing' if trend else 'rejected_prior_trend',break_i=None,retest_i=None,breakout_at=None,retest_at=None)
            reviews.append(r)
            if trend: active.append(r)
            break
        peaks.append(p)
    for r in reviews:
        if not r['prior_rise']: continue
        for mode,key in [('early','det_i'),('breakout','break_i'),('retest','retest_i')]:
            k=r[key]
            if k is None or k+1>=len(b): continue
            t=b.index[k]; path=m.loc[(m.index>=t)&(m.index<min(end,t+pd.Timedelta(minutes=750)))]
            if path.empty: continue
            for buffer in (.1,.25,.5):
                entry=path.open.iloc[0]*(1-.0002); stop=r['upper']+buffer*b.atr.iloc[k]; risk=stop-entry
                if risk<=0 or risk/entry>.05: continue
                target=entry-2*risk
                for policy in ('fixed','neckline_reclaim'):
                    reason='timeout'; price=path.close.iloc[-1]; exit_at=path.index[-1]; mfe=mae=0.; pending=False; snapshots={}
                    for j,(dt,row) in enumerate(path.iterrows()):
                        if pending: price=row.open; reason='signal_exit'; exit_at=dt; break
                        if row.high>=stop: price=max(stop,row.open); reason='stop'; exit_at=dt; break
                        if row.low<=target: price=target; reason='target'; exit_at=dt; break
                        mfe=max(mfe,(entry-row.low)/risk); mae=max(mae,(row.high-entry)/risk)
                        if j+1 in (15,45,75): snapshots[f'close_r_{(j+1)//15}']=(entry-row.close)/risk
                        if policy=='neckline_reclaim' and mode!='early' and (j+1)%15==0 and row.close>r['neckline']: pending=True
                    xp=price*1.0002; net=(entry-xp-.0005*(entry+xp))/risk
                    trades.append(dict(review_id=r['review_id'],mode=mode,buffer=buffer,policy=policy,regime=r['regime'],entry_time=t,exit_time=exit_at,entry=entry,stop=stop,target=target,exit=xp,reason=reason,net_r=net,mfe_r=mfe,mae_r=mae,**snapshots))
    raw=pd.DataFrame(trades); accepted=[]; skipped=[]
    if len(raw):
        for _,g in raw.groupby(['mode','buffer','policy']):
            last=None
            for row in g.sort_values(['entry_time','review_id']).to_dict('records'):
                if last is not None and row['entry_time']<=last: skipped.append(row); continue
                accepted.append(row); last=row['exit_time']
    ledger=pd.DataFrame(accepted); summary=[]
    if len(ledger):
        for key,g in ledger.groupby(['mode','buffer','policy']):
            for regime,h in [('all',g),*list(g.groupby('regime'))]:
                v=h.net_r; loss=-v[v<0].sum(); summary.append(dict(mode=key[0],buffer=key[1],policy=key[2],regime=regime,trades=len(v),wins=int((v>0).sum()),win_rate=100*(v>0).mean(),net_r=v.sum(),profit_factor=v[v>0].sum()/loss if loss else np.nan))
    return dict(coverage=pd.DataFrame(coverage),patterns=pd.DataFrame(reviews),candidate_trades=raw,trades=ledger,overlap_skips=pd.DataFrame(skipped),summary=pd.DataFrame(summary))
