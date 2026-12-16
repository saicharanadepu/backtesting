import numpy as np
import pandas as pd

def run(data,start,end,progress=lambda *a:None):
    start,end=pd.Timestamp(start),pd.Timestamp(end)
    m=data[['timestamp','open','high','low','close','volume']].copy(); m.index=pd.DatetimeIndex(pd.to_datetime(m.pop('timestamp'),unit='s',utc=True)); m=m.sort_index()
    if not m.index.is_unique: raise ValueError('Duplicate minute candles')
    b=m.resample('15min',label='right',closed='left').agg(dict(open='first',high='max',low='min',close='last',volume='sum')); count=m.close.resample('15min',label='right',closed='left').count(); b.loc[count!=15,:]=np.nan
    atr=pd.concat([b.high-b.low,(b.high-b.close.shift()).abs(),(b.low-b.close.shift()).abs()],axis=1).max(axis=1).rolling(14).mean(); h,l,c=b.high.to_numpy(),b.low.to_numpy(),b.close.to_numpy(); ts=b.index; rows=[]; rejected=[]; swings=[]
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
            why='symmetry' if gap>1 else 'depth' if depth<1.5 else 'trend' if decline<2 or q-anchor<3 else ''
            if why: rejected.append(dict(r,reason=why)); continue
            rows.append(r)
    cols=['id','first_bottom','second_bottom','detected','neckline','lower','atr','gap_atr','depth_atr','decline_atr','trend_bars']; patterns=pd.DataFrame(rows,columns=cols); chosen=patterns.sort_values(['detected','gap_atr','depth_atr'],ascending=[True,True,False]).drop_duplicates('second_bottom'); chosen=chosen.copy(); chosen['manual_label']='unreviewed'
    d=b.close.diff(); up=d.clip(lower=0).rolling(14).mean(); dn=(-d.clip(upper=0)).rolling(14).mean(); rsi=100*up/(up+dn).replace(0,np.nan); mom=b.close.diff(3)
    rules={'baseline':pd.Series(True,index=ts),'momentum':mom>0,'RSI':rsi>50,'candle':(b.close>b.open)&((b.close-b.open)>.6*(b.high-b.low)),'volume':b.volume>b.volume.shift().rolling(20).mean()*1.5,'structure':b.close>b.high.shift().rolling(5).max()}; rules['momentum + RSI']=rules['momentum']&rules['RSI']; reversal=(mom<0)&(mom.shift()>=0)
    trades=[]; decisions=[]; fee=.0005; slip=.0002
    for mode in ('early','breakout','retest'):
      for rule,mask in rules.items():
       for exit_rule in ('fixed','momentum_profit'):
        busy=start
        for r in chosen.itertuples():
            j=ts.searchsorted(r.detected); broken=False; entry_time=None
            for k in range(j,min(j+48,len(b))):
                t=ts[k]
                if t>=end or not np.isfinite(c[k]) or l[k]<r.lower: break
                was=broken; broken=broken or c[k]>r.neckline
                eligible=(k==j if mode=='early' else broken and not was if mode=='breakout' else was and l[k]<=r.neckline+.25*r.atr and c[k]>r.neckline)
                if eligible and t>=busy and bool(mask.iloc[k]): entry_time=t; break
            if entry_time is None: decisions.append(dict(id=r.id,mode=mode,rule=rule,exit_rule=exit_rule,reason='no eligible entry or overlap')); continue
            t=entry_time; path=m.loc[(m.index>=t)&(m.index<min(end,t+pd.Timedelta(hours=12)))]; expected=pd.date_range(t,periods=720,freq='min')
            if len(path)!=720 or not (path.index==expected).all(): decisions.append(dict(id=r.id,mode=mode,rule=rule,exit_rule=exit_rule,reason='incomplete minute coverage')); continue
            entry=path.open.iloc[0]*(1+slip); stop=r.lower-.25*r.atr; risk=entry-stop; target=entry+2*risk
            if risk<=0 or path.open.iloc[0]<=stop: continue
            reason='timeout'; price=path.close.iloc[-1]; xt=path.index[-1]
            for x in path.itertuples():
                if x.open<=stop or x.low<=stop: price=min(x.open,stop); reason='stop'
                elif x.open>=target or x.high>=target: price=target; reason='target'
                elif exit_rule=='momentum_profit' and x.Index>t and bool(reversal.get(x.Index,False)) and (x.open*(1-slip)-entry-fee*(entry+x.open*(1-slip)))>0: price=x.open; reason='profit_reversal'
                else: continue
                xt=x.Index; break
            price*=1-slip; net=(price-entry-fee*(entry+price))/risk; busy=xt+pd.Timedelta(minutes=1)
            trades.append(dict(id=r.id,mode=mode,rule=rule,exit_rule=exit_rule,entry_time=t,exit_time=xt,entry=entry,stop=stop,target=target,exit=price,net_r=net,reason=reason))
        progress(len(trades),max(1,len(chosen)*42),f'{mode} / {rule} / {exit_rule}')
    tr=pd.DataFrame(trades,columns=['id','mode','rule','exit_rule','entry_time','exit_time','entry','stop','target','exit','net_r','reason']); summary=[]
    for keys,g in tr.groupby(['mode','rule','exit_rule']):
        x=g.net_r; loss=-x[x<0].sum(); equity=x.cumsum(); dd=(equity.cummax().clip(lower=0)-equity).max(); summary.append(dict(zip(['mode','rule','exit_rule'],keys),trades=len(x),win_rate=100*(x>0).mean(),net_r=x.sum(),expectancy=x.mean(),profit_factor=x[x>0].sum()/loss if loss>1e-9 else np.nan,drawdown_r=dd))
    return dict(patterns=patterns,selected=chosen,rejected=pd.DataFrame(rejected),trades=tr,decisions=pd.DataFrame(decisions),summary=pd.DataFrame(summary),candles=b.reset_index(names='time'),status=pd.DataFrame([dict(candidates=len(patterns),selected=len(chosen),manual_validation=False,orderflow=False,unseen_validation=False)]))
