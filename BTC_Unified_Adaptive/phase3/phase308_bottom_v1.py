import numpy as np
import pandas as pd

def run(data,start,end,progress=lambda *a:None, geometry="baseline", expanded=True):
    start,end=pd.Timestamp(start),pd.Timestamp(end)
    m=data[['timestamp','open','high','low','close','volume']].copy(); m.index=pd.DatetimeIndex(pd.to_datetime(m.pop('timestamp'),unit='s',utc=True)); m=m.sort_index()
    if not m.index.is_unique: raise ValueError('Duplicate minute candles')
    b=m.resample('15min',label='right',closed='left').agg(dict(open='first',high='max',low='min',close='last',volume='sum')); count=m.close.resample('15min',label='right',closed='left').count(); b.loc[count!=15,:]=np.nan
    atr=pd.concat([b.high-b.low,(b.high-b.close.shift()).abs(),(b.low-b.close.shift()).abs()],axis=1).max(axis=1).rolling(14).mean(); h,l,c=b.high.to_numpy(),b.low.to_numpy(),b.close.to_numpy(); ts=b.index; rows=[]; rejected=[]; swings=[]
    progress(0,105 if expanded else 42,"Discovering patterns")
    for i in range(6,len(b)):
        p=i-3; w=l[p-3:i+1]
        if not np.isfinite(w).all() or np.argmin(w)!=3: continue
        swings.append(p)
        if not start<=ts[i]<end or not np.isfinite(atr.iloc[i]) or atr.iloc[i]<=0: continue
        a=atr.iloc[i]
        for q in reversed(swings[:-1]):
            if p-q>96: break
            if p-q<6 or q<3: continue
            left=max(0,q-48)
            if not np.isfinite(h[left:i+1]).all(): continue
            v=q+1+np.argmax(h[q+1:p]); anchor=left+np.argmax(h[left:q]); gap=abs(l[p]-l[q])/a; depth=(h[v]-max(l[p],l[q]))/a; decline=(h[anchor]-l[q])/a
            r=dict(id=f'DB{q}_{p}',first_bottom=ts[q],second_bottom=ts[p],detected=ts[i],neckline=h[v],lower=min(l[p],l[q]),atr=a,gap_atr=gap,depth_atr=depth,decline_atr=decline,trend_bars=q-anchor)
            r['swing_prominence_atr']=min(h[v]-l[q],h[v]-l[p])/a
            r['trend_efficiency']=(h[anchor]-l[q])/max(a, np.abs(np.diff(c[anchor:q+1])).sum())
            why='symmetry' if gap>(1.5 if geometry=='wide_symmetry' else 1) else 'depth' if depth<1.5 else 'trend' if decline<(3 if geometry=='strong_trend' else 2) or q-anchor<3 else 'swing' if geometry=='strong_swing' and r['swing_prominence_atr']<2.5 else ''
            if why: rejected.append(dict(r,reason=why)); continue
            rows.append(r)
    cols=['id','first_bottom','second_bottom','detected','neckline','lower','atr','gap_atr','depth_atr','decline_atr','trend_bars','swing_prominence_atr','trend_efficiency']; patterns=pd.DataFrame(rows,columns=cols); chosen=patterns.sort_values(['detected','gap_atr','depth_atr'],ascending=[True,True,False]).drop_duplicates('second_bottom'); chosen=chosen.copy(); chosen['manual_label']='unreviewed'
    d=b.close.diff(); up=d.clip(lower=0).rolling(14).mean(); dn=(-d.clip(upper=0)).rolling(14).mean(); rsi=100*up/(up+dn).replace(0,np.nan); mom=b.close.diff(3)
    rules={'baseline':pd.Series(True,index=ts),'momentum':mom>0,'RSI':rsi>50,'candle':(b.close>b.open)&((b.close-b.open)>.6*(b.high-b.low)),'volume':b.volume>b.volume.shift().rolling(20).mean()*1.5,'structure':b.close>b.high.shift().rolling(5).max()}; rules['momentum + RSI']=rules['momentum']&rules['RSI']; reversal=(mom<0)&(mom.shift()>=0)
    trades=[]; decisions=[]; fee=.0005; slip=.0002
    total=105 if expanded else 42; completed=0
    minute_index=m.index; minute_values=m[["open","high","low","close"]].to_numpy(); reversal_minutes=reversal.reindex(minute_index,fill_value=False).to_numpy(dtype=bool)
    progress(0,total,f"{len(chosen)} selected patterns; starting configurations")
    for mode in ('early','breakout','retest'):
      for rule,mask in rules.items():
       for exit_rule in (('fixed','momentum_profit','momentum_025','momentum_050','momentum_100') if expanded else ('fixed','momentum_profit')):
        busy=start
        progress(completed,total,f"{mode} / {rule} / {exit_rule}")
        for ri,r in enumerate(chosen.itertuples()):
            if ri % 100 == 0: progress(completed+ri/max(1,len(chosen)),total,f"{mode} / {rule} / {exit_rule}: pattern {ri}/{len(chosen)}")
            j=ts.searchsorted(r.detected); broken=False; entry_time=None; miss_reason="no entry trigger"
            for k in range(j,min(j+48,len(b))):
                t=ts[k]
                if t>=end or not np.isfinite(c[k]) or l[k]<r.lower:
                    miss_reason="end of period" if t>=end else "missing candle" if not np.isfinite(c[k]) else "pattern invalidated"; break
                was=broken; broken=broken or c[k]>r.neckline
                eligible=(k==j if mode=='early' else broken and not was if mode=='breakout' else was and l[k]<=r.neckline+.25*r.atr and c[k]>r.neckline)
                if eligible:
                    if t<busy: miss_reason="overlapping active trade"
                    elif not bool(mask.iloc[k]): miss_reason="confirmation rejected"
                    else: entry_time=t; break
            if entry_time is None: decisions.append(dict(id=r.id,mode=mode,rule=rule,exit_rule=exit_rule,reason=miss_reason)); continue
            t=entry_time; lo=minute_index.searchsorted(t); hi=minute_index.searchsorted(min(end,t+pd.Timedelta(hours=12)))
            if hi-lo!=720 or minute_index[lo]!=t or minute_index[hi-1]!=t+pd.Timedelta(minutes=719) or not np.all(np.diff(minute_index[lo:hi].asi8)==(minute_index[lo:lo+1]+pd.Timedelta(minutes=1)).asi8[0]-minute_index.asi8[lo]):
                decisions.append(dict(id=r.id,mode=mode,rule=rule,exit_rule=exit_rule,reason='incomplete minute coverage')); continue
            path=minute_values[lo:hi]; entry=path[0,0]*(1+slip); stop=r.lower-.25*r.atr; risk=entry-stop; target=entry+2*risk
            if risk<=0 or path[0,0]<=stop:
                decisions.append(dict(id=r.id,mode=mode,rule=rule,exit_rule=exit_rule,reason="invalid entry risk")); continue
            stops=(path[:,0]<=stop)|(path[:,2]<=stop); targets=(path[:,0]>=target)|(path[:,1]>=target)
            exits=np.zeros(len(path),dtype=bool)
            if exit_rule!='fixed':
                exits=reversal_minutes[lo:hi]&((path[:,0]*(1-slip)-entry-fee*(entry+path[:,0]*(1-slip)))/risk>{'momentum_profit':0,'momentum_025':.25,'momentum_050':.5,'momentum_100':1}[exit_rule]); exits[0]=False
            hits=np.flatnonzero(stops|targets|exits)
            reason='timeout'; price=path[-1,3]; xt=minute_index[hi-1]
            if len(hits):
                x=hits[0]; xt=minute_index[lo+x]
                if stops[x]: price=min(path[x,0],stop); reason='stop'
                elif targets[x]: price=target; reason='target'
                else: price=path[x,0]; reason='profit_reversal'
            price*=1-slip; net=(price-entry-fee*(entry+price))/risk; busy=xt+pd.Timedelta(minutes=1)
            trades.append(dict(id=r.id,mode=mode,rule=rule,exit_rule=exit_rule,entry_time=t,exit_time=xt,entry=entry,stop=stop,target=target,exit=price,net_r=net,reason=reason))
        completed+=1
        progress(completed,total,f"{mode} / {rule} / {exit_rule} complete")
    tr=pd.DataFrame(trades,columns=['id','mode','rule','exit_rule','entry_time','exit_time','entry','stop','target','exit','net_r','reason']); summary=[]
    for keys,g in tr.groupby(['mode','rule','exit_rule']):
        x=g.net_r; loss=-x[x<0].sum(); equity=x.cumsum(); dd=(equity.cummax().clip(lower=0)-equity).max(); summary.append(dict(zip(['mode','rule','exit_rule'],keys),trades=len(x),win_rate=100*(x>0).mean(),net_r=x.sum(),expectancy=x.mean(),profit_factor=x[x>0].sum()/loss if loss>1e-9 else np.nan,drawdown_r=dd))
    return dict(patterns=patterns,selected=chosen,rejected=pd.DataFrame(rejected),trades=tr,decisions=pd.DataFrame(decisions),summary=pd.DataFrame(summary),candles=b.reset_index(names='time'),status=pd.DataFrame([dict(candidates=len(patterns),selected=len(chosen),manual_validation=False,orderflow=False,unseen_validation=False)]))


def run_study(data,start,end,progress=lambda *a:None):
    results={}
    for i,geometry in enumerate(('baseline','wide_symmetry','strong_trend','strong_swing')):
        offset=0 if i==0 else 105+(i-1)*42
        progress(offset,231,geometry)
        result=run(data,start,end,progress=lambda n,t,s:progress(offset+n,231,f"{geometry}: {s}"),geometry=geometry,expanded=(geometry=='baseline'))
        for k,v in result.items():
            if k=='candles':
                if k not in results: results[k]=[v]
                continue
            results.setdefault(k,[]).append(v.assign(geometry=geometry))
    progress(231,231,'Complete')
    return {k:pd.concat(v,ignore_index=True) for k,v in results.items()}
