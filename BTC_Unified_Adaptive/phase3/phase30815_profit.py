import numpy as np
import pandas as pd

RULES=('momentum','structure','candle','rsi','two_of_four')
def signals(c):
    c=c.sort_values('time').copy(); c.index=pd.to_datetime(c.time,utc=True)
    d=c.close.diff(); up=d.clip(lower=0).rolling(14).mean(); dn=(-d.clip(upper=0)).rolling(14).mean(); rsi=100*up/(up+dn).replace(0,np.nan)
    mom=c.close.diff(3)
    return pd.DataFrame({'momentum':(mom>0)&(mom.shift()<=0),'structure':c.close>c.high.shift().rolling(5).max(),'candle':(c.close>c.open)&((c.close-c.open)>(c.high-c.low)*.6)&(c.close>c.high.shift()),'rsi':(rsi>50)&(rsi.shift()<=50)},index=c.index).fillna(False)

def replay(rec,data):
    s=signals(rec['candles']); s['two_of_four']=s.sum(axis=1)>=2
    m=data[['timestamp','open']].copy(); m.index=pd.to_datetime(m.pop('timestamp'),unit='s',utc=True); m=m.sort_index(); rows=[]
    # Frozen fixed-exit baseline trades only; no changes to entry selection.
    t=rec['trades']; t=t[(t.rule=='baseline') & (t.side=='SELL') & (~t.reentry.astype(bool))]
    for r in t.itertuples():
        start=pd.Timestamp(r.entry_time); end=pd.Timestamp(r.exit_minute); risk=r.stop-r.entry
        if risk<=0 or not np.isfinite(r.net_r): continue
        w=s.loc[(s.index>start)&(s.index<end)]
        for rule in RULES:
            for floor in (0.,.25,.5):
                net=r.net_r; reason='baseline_'+str(r.reason); exit_time=end
                for ts in w.index[w[rule]]:
                    if ts not in m.index: continue
                    raw=m.at[ts,'open']; price=float(raw)*1.0002
                    # Existing stop/target takes priority on gaps.
                    if raw>=r.stop or raw<=r.target: continue
                    value=(r.entry-price-.0005*(r.entry+price))/risk
                    if value>floor:
                        net=value; reason='profit_reversal'; exit_time=ts; break
                rows.append(dict(cohort=r.cohort,mode=r.mode,review_id=r.review_id,entry_time=start,rule=rule,min_net_r=floor,baseline_net_r=r.net_r,net_r=net,delta_r=net-r.net_r,reason=reason,exit_time=exit_time))
    out=pd.DataFrame(rows); rec['profit_exit_trades']=out
    if out.empty: rec['profit_exit_summary']=pd.DataFrame(); return rec
    out['protected_loss']=(out.reason=='profit_reversal')&(out.baseline_net_r<0); out['cut_winner']=(out.reason=='profit_reversal')&(out.delta_r<0)
    rec['profit_exit_summary']=out.groupby(['cohort','mode','rule','min_net_r']).agg(trades=('net_r','size'),baseline_r=('baseline_net_r','sum'),net_r=('net_r','sum'),expectancy=('net_r','mean'),delta_r=('delta_r','sum'),protected_losses=('protected_loss','sum'),cut_winners=('cut_winner','sum'),exits=('reason',lambda x:(x=='profit_reversal').sum())).reset_index()
    return rec
