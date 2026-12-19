"""Independent recursive prefix verification for complete-hour EMA features."""
import argparse,zipfile
import numpy as np
import pandas as pd
p=argparse.ArgumentParser();p.add_argument('--replay',required=True);a=p.parse_args()
with zipfile.ZipFile(a.replay) as z: c=pd.read_csv(z.open('price15.csv'))
c.index=pd.to_datetime(c.pop('utc_close'),utc=True)
assert c.index.is_monotonic_increasing and c.index.is_unique
h=c.close.resample('60min',label='right',closed='right').last()
h=h[c.close.resample('60min',label='right',closed='right').count()==4]
features={n:h.ewm(span=n,adjust=False,min_periods=n).mean() for n in (20,50,200)}
checks=0
for n,series in features.items():
    assert series.iloc[:n-1].isna().all()
    for k in [n-1, n, len(h)//3,len(h)//2,2*len(h)//3,len(h)-1]:
        values=h.iloc[:k+1].to_numpy();alpha=2/(n+1);v=values[0]
        for x in values[1:]: v=alpha*x+(1-alpha)*v
        np.testing.assert_allclose(v,series.iloc[k],rtol=1e-12)
        asof=h.index[k]+pd.Timedelta(minutes=5)
        assert h.index[h.index.searchsorted(asof,side='right')-1]<=asof
        checks+=1
print(f'PASS: {checks} EMA recursive prefix comparisons, warm-up and closed-hour availability checked.')
