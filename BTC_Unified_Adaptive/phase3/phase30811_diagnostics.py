import numpy as np
import pandas as pd

def support_room(swings,t,entry,stop):
    s=swings[(swings.confirmed_at<=t)&(swings.pivot_close<t)&(swings.side=='low')&(swings.scale=='external')&(swings.price<entry)]
    s=s[s.pivot_close>=t-pd.Timedelta(days=7)]
    return (entry-s.price.max())/(stop-entry) if len(s) and stop>entry else np.nan

def post_exit(trades,m,end):
    rows=[]
    if trades.empty:return pd.DataFrame()
    base=trades[(trades.cohort=='A_original')&(trades.rule=='baseline')&(trades.net_r<=0)]
    for r in base.itertuples():
        t=pd.Timestamp(r.exit_minute)+pd.Timedelta(minutes=1); risk=r.stop-r.entry
        for hours in (1,4,12):
            until=t+pd.Timedelta(hours=hours); w=m.iloc[m.index.searchsorted(t):m.index.searchsorted(min(until,end))]
            complete=until<=end and len(w)==hours*60 and w.index.equals(pd.date_range(t,periods=hours*60,freq='min').as_unit('ns'))
            rows.append(dict(review_id=r.review_id,mode=r.mode,exit_reason=r.reason,hours=hours,complete=complete,post_exit_mfe_r=(r.entry-w.low.min())/risk if complete else np.nan,target_later=bool(w.low.min()<=r.target) if complete else None,diagnostic_only=True))
    return pd.DataFrame(rows)
