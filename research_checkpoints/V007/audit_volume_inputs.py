"""Independently reconcile closed-bar VWAP/RVOL calculations at sample timestamps."""
import argparse,zipfile
import pandas as pd
import numpy as np
p=argparse.ArgumentParser();p.add_argument('--replay',required=True);a=p.parse_args()
with zipfile.ZipFile(a.replay) as z:
    c=pd.read_csv(z.open('price15.csv'))
c.index=pd.to_datetime(c.pop('utc_close'),utc=True)
assert c.index.is_monotonic_increasing and c.index.is_unique
session=(c.index-pd.Timedelta(minutes=15)).floor('D')
tp=(c.high+c.low+c.close)/3
vwap=(tp*c.volume).groupby(session).cumsum()/c.volume.groupby(session).cumsum().replace(0,np.nan)
hour=c.resample('60min',label='right',closed='right').agg(dict(volume='sum'))
hour=hour[c.close.resample('60min',label='right',closed='right').count()==4]
rvol=hour.volume/hour.volume.shift(1).rolling(20,min_periods=20).median().replace(0,np.nan)
checks=0
for year in [2020,2021,2022]:
    for month in [1,4,7,10]:
        for hour_of_day in [0,5,12,23]:
            now=pd.Timestamp(year=year,month=month,day=15,hour=hour_of_day,tz='UTC')+pd.Timedelta(minutes=5)
            available=c.loc[:now]
            latest=available.iloc[-1]; stamp=available.index[-1]
            assert stamp<=now and now-stamp<=pd.Timedelta(minutes=14)
            current=available[(available.index-pd.Timedelta(minutes=15)).floor('D')==now.floor('D')]
            if hour_of_day==0:
                assert current.empty and (stamp-pd.Timedelta(minutes=15)).floor('D')!=now.floor('D')
            else:
                expected=(((current.high+current.low+current.close)/3)*current.volume).sum()/current.volume.sum()
                np.testing.assert_allclose(vwap.loc[stamp],expected)
            hours=hour.loc[:now]
            assert len(hours)>=21 and hours.index[-1]<=now and now-hours.index[-1]<=pd.Timedelta(minutes=59)
            expected=hours.volume.iloc[-1]/hours.volume.iloc[-21:-1].median()
            np.testing.assert_allclose(rvol.loc[hours.index[-1]],expected)
            checks+=1
print(f'PASS: {checks} independent prefix checks of closed-candle VWAP and RVOL, including UTC reset; no later rows used.')
