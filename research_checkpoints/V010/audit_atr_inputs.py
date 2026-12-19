"""Independently recompute each signal-time ATR ratio with finite trailing windows."""
import argparse,zipfile,math
from pathlib import Path
import pandas as pd,numpy as np
from atr_regime import eligible,MODES
p=argparse.ArgumentParser();p.add_argument('--replay',required=True);a=p.parse_args()
root=Path(__file__).resolve().parent
with zipfile.ZipFile(a.replay) as z:
    f=pd.read_csv(z.open('price15.csv'),usecols=['utc_close','high','low','close'])
f.index=pd.to_datetime(f.pop('utc_close'),utc=True)
hour=f.resample('60min',label='right',closed='right').agg({'high':'max','low':'min','close':'last'})
hour=hour[f.close.resample('60min',label='right',closed='right').count()==4]
def lookup(frame,tf,stamp):
    i=frame.index.searchsorted(stamp,side='right')-1
    w=96 if tf==15 else 24
    if i<w+13 or stamp-frame.index[i]>pd.Timedelta(minutes=tf-1):return np.nan
    x=frame.iloc[max(0,i-w-14):i+1]
    h,l,c=[x[k].to_numpy() for k in ['high','low','close']]
    tr=np.maximum(h-l,np.maximum(abs(h-np.r_[np.nan,c[:-1]]),abs(l-np.r_[np.nan,c[:-1]])))
    tr[0]=h[0]-l[0]
    at=np.array([np.mean(tr[j-13:j+1])/c[j] for j in range(len(c)-w-1,len(c))])
    return at[-1]/np.median(at[:-1])
n=0
for cid,pattern in [('BF-L01','Bull Flag Continuation'),('BEF-L01','Bear Flag Continuation'),('DB-L01','Double Bottom')]:
    d=pd.read_csv(root/'results'/f'{cid}_atr_decisions.csv')
    for r in d.to_dict('records'):
        stamp=pd.Timestamp(r['detected_at'])
        x,y=lookup(f,15,stamp),lookup(hour,60,stamp)
        np.testing.assert_allclose([x,y],[r['atr_ratio15'],r['atr_ratio60']],rtol=1e-10,equal_nan=True)
        for m in MODES:assert eligible(pattern,m,x,y)==r[m]
        n+=1
print(f'PASS: {n} signal timestamps, two independent closed-bar ATR ratio computations per signal and all five gate decisions.')
