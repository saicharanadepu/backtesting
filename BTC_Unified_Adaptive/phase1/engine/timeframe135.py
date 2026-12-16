import pandas as pd
import numpy as np
MONTH='1mo'
TIMEFRAMES=(1,3,5,15,30,60,120,240,360,480,720,1440,10080,MONTH)
def label(tf):
    if tf==MONTH:return '1 month'
    if tf==10080:return '1W'
    if tf%1440==0:return f'{tf//1440}D'
    if tf%60==0:return f'{tf//60}H'
    return f'{tf}m'
def parse(value):
    if str(value).strip().lower() in ('1mo','monthly'):return MONTH
    n=int(str(value).strip())
    if n<=0:raise ValueError('Timeframes must be positive whole minutes')
    return n
def bars(m,tf):
    tf=parse(tf)
    if m.empty:return m.copy()
    if m.index.tz is None or str(m.index.tz)!='UTC':raise ValueError('UTC source required')
    if not m.index.is_monotonic_increasing or not m.index.is_unique or not m.index.floor('min').equals(m.index) or m.index[-1]-m.index[0]!=pd.Timedelta(minutes=len(m)-1):
        raise ValueError('Expected continuous UTC minutes')
    if tf==1:
        out=m.copy(deep=False);out.index=m.index+pd.Timedelta(minutes=1);return out
    if tf==MONTH:
        g=m.resample('MS',closed='left',label='left')
        counts=g.size()
        good=counts.eq(counts.index.days_in_month*1440)
    else:
        if tf>len(m):return m.iloc[:0].copy()
        anchor=pd.Timestamp('1970-01-05' if tf%10080==0 else '1970-01-01',tz='UTC')
        g=m.resample(f'{tf}min',origin=anchor,closed='left',label='right')
        good=g.size().eq(tf)
    out=g.agg(dict(open='first',high='max',low='min',close='last',volume='sum')).loc[good]
    if tf==MONTH:out.index=out.index+pd.offsets.MonthBegin(1)
    return out
def alignment(series):
    rows=[]
    for (method,tf),trend in series.items():
        for (other,h),upper in series.items():
            if method!=other or tf==MONTH or (h!=MONTH and h<=tf) or (h==MONTH and tf>=28*1440): continue
            y=upper.reindex(trend.index,method='ffill')
            both=y.isin(['bullish','bearish'])&trend.isin(['bullish','bearish'])
            rows.append(dict(method=method,tf=label(tf),higher=label(h),both_directional=int(both.sum()),
                aligned=int((both&trend.eq(y)).sum()),opposed=int((both&trend.ne(y)).sum()),missing_higher=int(y.isna().sum())))
    return pd.DataFrame(rows)
