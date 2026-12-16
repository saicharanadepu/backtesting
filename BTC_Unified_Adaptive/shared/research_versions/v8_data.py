import numpy as np
import pandas as pd

def audit(frame,step):
    x=frame[['timestamp','open','high','low','close','volume']].apply(pd.to_numeric,errors='coerce')
    gaps=x.timestamp.diff().dropna()
    invalid=(~np.isfinite(x)).any(axis=1)|(x.low<=0)|(x.volume<0)|(x.high<x[['open','close','low']].max(axis=1))|(x.low>x[['open','close','high']].min(axis=1))
    return dict(ok=bool(len(x) and not invalid.any() and gaps.eq(step).all()),rows=len(x),invalid=int(invalid.sum()),irregular_intervals=int(gaps.ne(step).sum()))

def features(frame):
    x=frame.reset_index(drop=True); v=x.volume; c=x.close; typical=(x.high+x.low+c)/3
    day=pd.to_datetime(x.timestamp,unit='s',utc=True).dt.floor('D')
    out=pd.DataFrame({'signal_at':x.timestamp})
    out['daily_vwap_proxy']=(typical*v).groupby(day).cumsum()/v.groupby(day).cumsum().replace(0,np.nan)
    out['rolling_vwap_proxy']=(typical*v).rolling(20).sum()/v.rolling(20).sum().replace(0,np.nan)
    buy=pd.to_numeric(x.get('taker_buy_base_volume',pd.Series(np.nan,index=x.index)),errors='coerce'); valid=buy.between(0,v)
    out['delta']=(2*buy-v).where(valid); out['delta_ratio']=out.delta/v.replace(0,np.nan)
    out['daily_cvd']=out.delta.groupby(day).cumsum().where(valid.groupby(day).cummin())
    return out
