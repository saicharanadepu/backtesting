"""Confirmation filters for existing SMC entries. Input must contain only closed candles."""
import numpy as np

VARIANTS=("RSI-MOM-v1","RSI-REG-v1","RSI-HID-v1","RSI-VOL-v1","RSI-HTF-v1")

def confirmations(d, side, htf_aligned=False):
    if side not in (1,-1) or len(d)<100:
        return ()
    delta=d.close.astype(float).diff()
    gain=delta.clip(lower=0).ewm(alpha=1/14,adjust=False,min_periods=14).mean()
    loss=(-delta.clip(upper=0)).ewm(alpha=1/14,adjust=False,min_periods=14).mean()
    rsi=100*gain/(gain+loss).replace(0,np.nan)
    if not np.isfinite(rsi.iloc[-2:]).all():
        return ()
    momentum=side*(rsi.iloc[-1]-50)>0 and side*(rsi.iloc[-1]-rsi.iloc[-2])>0
    a=(d.low if side==1 else d.high).to_numpy()
    piv=[i for i in range(max(3,len(a)-60),len(a)-3)
         if all(side*(a[i]-a[j])<0 for j in range(i-3,i+4) if j!=i)]
    regular=hidden=False
    if len(piv)>=2:
        i,j=piv[-2:]
        if len(a)-1-j<=10 and np.isfinite([rsi.iloc[i],rsi.iloc[j]]).all():
            price=side*(a[j]-a[i]); oscillator=side*(rsi.iloc[j]-rsi.iloc[i])
            regular=price<0 and oscillator>0
            hidden=price>0 and oscillator<0
    base=d.volume.iloc[-21:-1].mean()
    volume=bool(np.isfinite(base) and base>0 and d.volume.iloc[-1]>=1.2*base)
    any_rsi=momentum or regular or hidden
    return tuple(v for v,ok in zip(VARIANTS,(momentum,regular,hidden,any_rsi and volume,any_rsi and htf_aligned)) if ok)
