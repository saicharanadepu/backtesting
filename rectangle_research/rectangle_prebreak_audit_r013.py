"""R013 exploratory entry diagnostic. Labels never used to produce features."""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
from rectangle_trade_replay import Config,load,features

METRICS=['compression','rvol','prior_rvol','impulse_atr','body_fraction','prior_momentum_atr','acceleration_atr','vwap_distance_atr','penetration_width','room_r','range_atr']

def audit(x,e,cfg):
    x=x.copy()
    x['slow_atr']=x.atr.ewm(span=56,adjust=False,min_periods=56).mean()
    x['prior_rv']=x.rv.shift()
    x['prior_mom']=x.close.diff().shift().ewm(span=5,min_periods=5,adjust=False).mean()
    result=[]
    for rid,g in e.groupby('rectangle_id',sort=False):
        g=g.sort_values('at');first=g.iloc[0]
        if first.event!='rectangle_confirmed':continue
        lower,upper=first.lower,first.upper;width=upper-lower
        if width<=0:continue
        end=g[~g.event.isin(['rectangle_confirmed','rectangle_matured'])]
        cutoff=end['at'].iloc[0] if len(end) else x.index[-1]
        for i in range(x.index.searchsorted(first['at'],side='right'),x.index.searchsorted(cutoff,side='right')):
            q=x.iloc[i];t=x.index[i];prev=x.close.iat[i-1];a=q.atr
            if not np.isfinite(a) or a<=0:continue
            gap=cfg.atr_buffer*a
            d=1 if q.close>upper+gap and prev<=upper+gap else -1 if q.close<lower-gap and prev>=lower-gap else 0
            if not d:continue
            level=upper if d==1 else lower
            stop=min(level,q.low)-gap if d==1 else max(level,q.high)+gap
            risk=d*(q.close-stop)
            direction='bullish' if d==1 else 'bearish'
            opposed='bearish' if d==1 else 'bullish'
            # Post-cross frozen lifecycle label, not an entry-time feature.
            confirmed=bool(((g.event=='breakout')&(g.side==d)&(g['at']>=t)).any())
            result.append(dict(rectangle_id=rid,decision=t,side=d,setup_breakout=confirmed,
                context_ok=q.trend60==direction and q.trend240 in (direction,'sideways','transitional'),
                compression=a/q.slow_atr,rvol=q.rv,prior_rvol=q.prior_rv,
                impulse_atr=d*(q.close-q.open)/a,body_fraction=d*(q.close-q.open)/max(q.high-q.low,1e-12),
                prior_momentum_atr=d*q.prior_mom/a,acceleration_atr=d*(q.close-prev-q.prior_mom)/a,
                vwap_distance_atr=d*(q.close-q.vwap)/a,penetration_width=d*(q.close-level)/width,
                room_r=d*(level+d*width-q.close)/risk if risk>0 else np.nan,range_atr=width/a))
            break
    return pd.DataFrame(result)

def summarize(d,label,subset):
    out=[]
    for m in METRICS:
        a=d.loc[d[label]==True,m].dropna();b=d.loc[d[label]==False,m].dropna()
        auc=((a.to_numpy()[:,None]>b.to_numpy()).sum()+.5*(a.to_numpy()[:,None]==b.to_numpy()).sum())/(len(a)*len(b)) if len(a) and len(b) else np.nan
        out.append(dict(subset=subset,metric=m,n_positive=len(a),n_negative=len(b),positive_median=a.median(),negative_median=b.median(),auc=auc))
    return out

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('report',type=Path);p.add_argument('events',type=Path);p.add_argument('trades',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    b,e,ctx=load(a.report,a.events);x=features(b,ctx);d=audit(x,e,Config())
    trades=pd.read_csv(a.trades,parse_dates=['decision']);trades=trades[trades.model=='context']
    d=d.merge(trades[['rectangle_id','decision','net_usdt']],on=['rectangle_id','decision'],how='left',validate='one_to_one')
    t=d[d.net_usdt.notna()].copy();t['win']=t.net_usdt>0
    out=summarize(d,'setup_breakout','all_crosses')+summarize(d[d.context_ok],'setup_breakout','context_aligned')+summarize(t,'win','executed')
    a.out.mkdir(exist_ok=False,parents=True)
    d.to_csv(a.out/'cross_audit.csv',index=False);pd.DataFrame(out).to_csv(a.out/'feature_summary.csv',index=False)
    print('crosses',len(d),'setup confirmed',d.setup_breakout.sum(),'context',d.context_ok.sum(),'executed',len(t),'wins',t.win.sum())
    print(pd.DataFrame(out).round(3).to_string(index=False))
