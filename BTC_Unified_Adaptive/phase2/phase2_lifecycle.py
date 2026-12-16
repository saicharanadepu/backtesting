"""Post-replay evidence, preserving baseline trades. Closed-bar indicators only."""
import numpy as np
import pandas as pd

def analyze(trades, bars, fee, slip, progress=lambda x:None):
    f=bars.copy(); t=f.index.asi8//10**9
    c=f.close; change=c.diff(); up=change.clip(lower=0).ewm(alpha=1/14,adjust=False,min_periods=14).mean(); dn=(-change.clip(upper=0)).ewm(alpha=1/14,adjust=False,min_periods=14).mean()
    rsi=100*up/(up+dn); mom=c.pct_change(5); vol=f.get('volume',pd.Series(np.nan,index=f.index)); rv=vol/vol.shift().rolling(20).mean(); delta=f.get('delta',pd.Series(np.nan,index=f.index)); cvd=delta.cumsum(); out=[]; alternatives=[]
    o,h,l,cl=[f[k].to_numpy() for k in ['open','high','low','close']]
    for count,x in enumerate(trades.itertuples(),1):
        if count==1 or count%100==0 or count==len(trades): progress(f"Lifecycle {count}/{len(trades)} · {x.pattern} · {x.method}")
        j=np.searchsorted(t,x.entry_at,side='right'); k=np.searchsorted(t,x.exit_at); s=x.side; risk=s*(x.entry-x.sl)
        if j>k or k>=len(t) or risk<=0: continue
        # Exit candle extremes are ambiguous; exclude them from confirmed excursion.
        fav=(h[j:k]-x.entry)/risk if s==1 else (x.entry-l[j:k])/risk
        adv=(x.entry-l[j:k])/risk if s==1 else (h[j:k]-x.entry)/risk
        mfe=max(0,float(np.max(fav))) if len(fav) else 0.; mae=max(0,float(np.max(adv))) if len(adv) else 0.
        if np.isfinite(x.exit_price): mfe=max(mfe,s*(x.exit_price-x.entry)/risk); mae=max(mae,-s*(x.exit_price-x.entry)/risk)
        p=max(0,j-1); peak=j+int(np.argmax(fav)) if len(fav) else p; last=max(p,k-1)
        flags=[]
        if rv.iloc[p]<1: flags.append('LOW_PREENTRY_RVOL')
        if s*mom.iloc[p]<0: flags.append('OPPOSING_PREENTRY_MOMENTUM')
        if s*(rsi.iloc[last]-rsi.iloc[peak])<0: flags.append('RSI_WEAKENED_AFTER_PEAK')
        if s*mom.iloc[last]<0: flags.append('OPPOSING_LATE_MOMENTUM')
        if rv.iloc[last]<rv.iloc[peak]: flags.append('RVOL_DECLINED')
        if s*(cvd.iloc[last]-cvd.iloc[peak])<0: flags.append('DELTA_WEAKENED')
        support=[]
        if s*mom.iloc[p]>0: support.append('ALIGNED_MOMENTUM')
        if rv.iloc[p]>1: support.append('ABOVE_AVERAGE_VOLUME')
        if s*(rsi.iloc[p]-50)>0: support.append('ALIGNED_RSI')
        key=dict(formation_id=x.formation_id,pattern=x.pattern,method=x.method,side=s,regime=x.regime,sample=x.sample,entry_at=x.entry_at,status=x.status)
        out.append(dict(key,net_r=x.net_r,mfe_r=mfe,mae_r=mae,profit_to_loss=bool(mfe>0 and x.net_r<0),giveback_r=mfe-x.net_r,pre_rsi=rsi.iloc[p],pre_rvol=rv.iloc[p],pre_momentum=mom.iloc[p],pre_delta=delta.iloc[p],peak_rsi=rsi.iloc[peak],late_rsi=rsi.iloc[last],late_rvol=rv.iloc[last],late_momentum=mom.iloc[last],warning_flags='|'.join(flags),support_flags='|'.join(support),delta_available=bool(delta.iloc[j:k+1].notna().all()),exit_bar_excursion='excluded_ambiguous'))
        for model in ['breakeven_1R','trail_1R_after_1R','partial_half_1R']:
            stop=x.sl; best=0.; remaining=1.; realized=0.; exit_at=x.exit_at; result=np.nan
            def net(raw):
                ep=raw*(1-s*slip); return (s*(ep-x.entry)-fee*(ep+x.entry))/risk
            for i in range(j,k+1):
                if (l[i]<=stop if s==1 else h[i]>=stop):
                    result=realized+remaining*net(min(o[i],stop) if s==1 else max(o[i],stop)); exit_at=int(t[i]); break
                if model=='partial_half_1R' and remaining==1 and (h[i]>=x.entry+risk if s==1 else l[i]<=x.entry-risk):
                    realized=.5*net(x.entry+s*risk); remaining=.5
                if (h[i]>=x.tp if s==1 else l[i]<=x.tp):
                    result=realized+remaining*net(x.tp); exit_at=int(t[i]); break
                if i==k and x.status=='TIMEOUT': result=realized+remaining*net(cl[i])
                # Update stops only for next bar, using closed candle.
                best=max(best,s*(cl[i]-x.entry)/risk)
                if best>=1 and model!='partial_half_1R':
                    level=x.entry+s*risk*(max(0,best-1) if model.startswith('trail') else 0)
                    stop=max(stop,level) if s==1 else min(stop,level)
            alternatives.append(dict(key,exit_model=model,exit_at=exit_at,baseline_net_r=x.net_r,alternative_net_r=result,delta_r=result-x.net_r))
    evidence=pd.DataFrame(out); alt=pd.DataFrame(alternatives); comparisons=[]
    if not evidence.empty:
        for keys,g in evidence.groupby(['pattern','method','side','regime','sample']):
            for flag in sorted(set('|'.join(g.warning_flags).split('|'))- {''}):
                for present in [True,False]:
                    q=g[g.warning_flags.str.split('|').apply(lambda a:flag in a)==present]; comparisons.append(dict(zip(['pattern','method','side','regime','sample'],keys),warning=flag,present=present,count=len(q),wins=int(q.net_r.gt(0).sum()),losses=int(q.net_r.lt(0).sum()),expectancy=q.net_r.mean()))
    return {'trade_lifecycle':evidence,'exit_comparison':alt,'failure_comparison':pd.DataFrame(comparisons)}
