"""V8 causal candle data audit and feature foundation."""
import numpy as np
import pandas as pd

def audit(frame, step):
    required=['timestamp','open','high','low','close','volume']
    missing=sorted(set(required)-set(frame.columns))
    if missing:
        return dict(ok=False,missing_columns=missing)
    x=frame[required].apply(pd.to_numeric,errors='coerce')
    t=x.timestamp
    invalid=(~np.isfinite(x)).any(axis=1)|(x.low<=0)|(x.volume<0)|(x.high<x[['open','close','low']].max(axis=1))|(x.low>x[['open','close','high']].min(axis=1))
    gaps=t.diff().dropna()
    result=dict(rows=len(x),invalid=int(invalid.sum()),duplicates=int(t.duplicated().sum()),non_increasing=int((gaps<=0).sum()),irregular_intervals=int((gaps!=step).sum()),missing_bars=int(((gaps[gaps>step]//step)-1).sum()))
    result['ok']=bool(len(x)>0 and not any(result[k] for k in ('invalid','duplicates','non_increasing','irregular_intervals')))
    return result

def features(frame):
    x=frame.reset_index(drop=True)
    c,h,l,v=[x[k].astype(float) for k in ('close','high','low','volume')]
    typical=(h+l+c)/3
    day=pd.to_datetime(x.timestamp,unit='s',utc=True).dt.floor('D')
    out=pd.DataFrame({'signal_at':x.timestamp})
    out['daily_vwap_proxy']=(typical*v).groupby(day).cumsum()/v.groupby(day).cumsum().replace(0,np.nan)
    out['rolling_vwap_proxy']=(typical*v).rolling(20).sum()/v.rolling(20).sum().replace(0,np.nan)
    out['prior_high']=h.shift().rolling(50).max()
    out['prior_low']=l.shift().rolling(50).min()
    out['range_position']=(c-out.prior_low)/(out.prior_high-out.prior_low).replace(0,np.nan)
    if 'taker_buy_base_volume' in x:
        buy=pd.to_numeric(x.taker_buy_base_volume,errors='coerce')
        valid=buy.between(0,v)
        out['delta']=(2*buy-v).where(valid)
        out['daily_cvd']=out.delta.groupby(day).cumsum().where(valid.groupby(day).cummin())
        out['delta_ratio']=out.delta/v.replace(0,np.nan)
    return out
