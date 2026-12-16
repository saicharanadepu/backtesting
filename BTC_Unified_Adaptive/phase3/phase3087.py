import pandas as pd
import numpy as np
from phase3085 import execute as recognize
from phase305 import signals
from phase3069_replay import replay
from phase3067 import aggregate, features

def run(data,start,end,folder='',progress=lambda n,t,label:None):
    rec=recognize(data,start,end,progress); p=rec['patterns']; b=rec['candles'].set_index('time'); b.index-=pd.Timedelta(minutes=15)
    m=data[['timestamp','open','high','low','close','volume']].copy(); m.index=pd.to_datetime(m.pop('timestamp'),unit='s',utc=True); m=m.sort_index()
    if not m.index.is_unique: raise ValueError('Duplicate source candles')
    b['volume']=m.volume.resample('15min').sum().reindex(b.index); b['atr']=pd.concat([b.high-b.low,(b.high-b.close.shift()).abs(),(b.low-b.close.shift()).abs()],axis=1).max(axis=1).rolling(14).mean(); x=signals(b)
    rules={'baseline':pd.Series(True,index=b.index),'RSI slope':x.slope<0,'RSI divergence':x['regular_div_-1'],'momentum':x.momentum<0,'candlestick':x['opposing_body_1'],'volume pressure':x['volume_pressure_1'],'structure break':x['structure_break_1'],'liquidity rejection':(b.high>b.high.shift().rolling(20).max())&(b.close<b.high.shift().rolling(20).max())}
    flow_status='not requested'
    if folder.strip():
        try:
            o,a=aggregate(folder,start,end,lambda n,t:progress(n,t,'Order flow')); o=features(o,b); w=o.loc[(o.index>=start)&(o.index<end)]; bad=(w.volume.isna()|((w.volume-b.volume.reindex(w.index)).abs()/b.volume.reindex(w.index).replace(0,np.nan)>.01)|((w.high-b.high.reindex(w.index)).abs()>.11)|((w.low-b.low.reindex(w.index)).abs()>.11));
            if bad.any() or a.id_gaps.sum() or len(w)!=int((end-start)/pd.Timedelta(minutes=15)): raise ValueError('Order flow coverage or reconciliation failed')
            rules.update({'delta':o.delta<-.1,'CVD':o.cvd_change<0,'VWAP':b.close<o.vwap,'footprint':o.diagonal_down>0,'absorption proxy':(o.delta>.1)&((b.high-b.close)/(b.high-b.low).replace(0,np.nan)>.65)&(o.rvol>1.5)}); flow_status='reconciled'
        except Exception as e: flow_status='unavailable: '+str(e)
    # Reuse 3.08.6 swing-chain gate via its actual audit interface.
    import io,zipfile
    from phase3086 import audit
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w') as z:
        for name in ('patterns','candles','swings'): z.writestr(name+'.csv',rec[name].to_csv(index=False))
    buf.seek(0); audited,alternatives,labels,_=audit(buf); rec.update(refined=audited,alternatives=alternatives,manual_review=labels)
    eligible=audited[audited.refined_significance.isin(['major_candidate','local_candidate'])]; candidates=[]; trades=[]; decisions=[]; summary=[]
    for r in eligible.itertuples():
        for mode,col in [('early','detected_at'),('breakout','breakout_at'),('retest','retest_at')]:
            t=getattr(r,col)
            if pd.isna(t) or (pd.notna(r.failure_at) and r.failure_at<=t): continue
            j=b.index.get_indexer([t])[0]; k=j-1
            if j<1 or t>=end or t<start: continue
            candidates.append((t,j,k,mode,r))
    candidates.sort(key=lambda v:(v[0],v[4].review_id)); fee=.0005; slip=.0002
    for idx,(mode,rule) in enumerate([(m,n) for m in ('early','breakout','retest') for n in rules]):
        progress(idx,3*len(rules),'Independent confirmation replay'); last=None; rr=[]
        for t,j,k,md,r in candidates:
            if md!=mode: continue
            reason='accepted'; mask=rules[rule].reindex(b.index); flag=mask.iloc[k]
            if pd.isna(flag) or not bool(flag): reason='confirmation_rejected'
            elif last is not None and t<=last: reason='overlap'
            elif t not in m.index: reason='missing_entry_minute'
            entry=float(m.loc[t,'open'])*(1-slip) if t in m.index else np.nan; stop=r.upper+.25*r.atr; dist=stop-entry; target=entry-2*dist
            if reason=='accepted' and (not np.isfinite(dist) or dist<=0 or target<=0): reason='invalid_risk'
            if reason=='accepted':
                finish=min(j+49,len(b)-1,b.index.searchsorted(end)-1)
                path=m.loc[(m.index>=t)&(m.index<b.index[finish]+pd.Timedelta(minutes=15))]; expected=pd.date_range(t,periods=(finish-j+1)*15,freq='min')
                if not path.index.equals(expected): reason='incomplete_minute_data'
                else:
                    out=replay(m,b,x,j,finish,entry,stop,target,-1,'fixed',fee,slip); last=out['exit_minute']; net=out['net_per_unit']/dist; rr.append(net); trades.append(dict(mode=mode,rule=rule,review_id=r.review_id,significance=r.refined_significance,side='SELL',entry_time=t,entry=entry,stop=stop,target=target,net_r=net,**out))
            decisions.append(dict(mode=mode,rule=rule,review_id=r.review_id,time=t,decision=reason))
        a=np.array(rr); equity=np.r_[0,a.cumsum()]; losses=-a[a<0].sum(); summary.append(dict(mode=mode,rule=rule,trades=len(a),wins=int((a>0).sum()),win_rate=100*(a>0).mean() if len(a) else np.nan,net_r=a.sum(),expectancy=a.mean() if len(a) else np.nan,profit_factor=a[a>0].sum()/losses if losses else np.nan,drawdown_r=(np.maximum.accumulate(equity)-equity).max(),status='INSUFFICIENT_SAMPLE' if len(a)<30 else 'UNVALIDATED'))
    rec.update(summary=pd.DataFrame(summary),trades=pd.DataFrame(trades),decisions=pd.DataFrame(decisions),run_status=pd.DataFrame([dict(flow=flow_status,eligible=len(eligible),manual_validation=False,unseen_validation=False,combined_tests='pending independent review',funding=False)])); return rec
