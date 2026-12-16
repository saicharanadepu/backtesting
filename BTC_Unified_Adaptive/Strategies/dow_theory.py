"""Causal closed-candle Dow-inspired research models."""
import pandas as pd
import math

def detect_dow(d,side,sid,model,htf=None):
    out={"Direction":"Long" if side==1 else "Short","Stage":"WAIT","Model":model,"Strategy ID":sid}
    if len(d)<65: return out
    h,l,c,o=(d.high,d.low,d.close,d.open) if side==1 else (-d.low,-d.high,-d.close,-d.open)
    v=d.volume
    atr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1).rolling(14).mean().iloc[-1]
    if not math.isfinite(atr) or atr<=0: return out
    # Compare completed, nonoverlapping swing windows, excluding signal bar.
    a,b=h.iloc[-21:-11].max(),h.iloc[-11:-1].max()
    x,y=l.iloc[-21:-11].min(),l.iloc[-11:-1].min()
    trend=b>a and y>x
    breakout=c.iloc[-1]>b and c.iloc[-2]<=b
    volume=v.iloc[-1]>=1.2*v.iloc[-21:-1].median()
    rebound=c.iloc[-1]>h.iloc[-2] and c.iloc[-1]>o.iloc[-1]
    pullback=l.iloc[-4:-1].min()<c.iloc[-11:-4].mean()
    old_down=a<h.iloc[-31:-21].max() and x<l.iloc[-31:-21].min()
    narrow=(b-y)<3*atr
    sweep=l.iloc[-1]<y and c.iloc[-1]>y
    def aligned(frame):
        if frame is None or len(frame)<21: return False
        hi,lo=(frame.high,frame.low) if side==1 else (-frame.low,-frame.high)
        return bool(hi.iloc[-10:].max()>hi.iloc[-20:-10].max() and lo.iloc[-10:].min()>lo.iloc[-20:-10].min())
    # DOW09 is disabled because its definition requires a second-asset peer series.
    rules={"DOW06":trend and breakout and aligned(htf),"DOW01":trend and breakout,"DOW02":old_down and breakout,"DOW03":trend and pullback and rebound,"DOW04":breakout and volume,"DOW05":trend and pullback and rebound and l.iloc[-4:-1].min()>x,"DOW07":side==1 and narrow and breakout and volume,"DOW08":side==-1 and narrow and breakout and volume,"DOW10":trend and sweep and rebound}
    if not rules.get(sid,False): return out
    entry=float(c.iloc[-1]); stop=float(min(l.iloc[-4:])-0.2*atr); risk=entry-stop
    if risk<=0 or not all(math.isfinite(z) for z in (entry,stop,risk)): return out
    stamp=pd.to_datetime(d.timestamp.iloc[-1],unit="s",utc=True)
    out.update({"Stage":"RETEST","Reference entry":side*entry,"Stop":side*stop,"TP1":side*(entry+risk),"TP2":side*(entry+2*risk),"TP3":side*(entry+3*risk),"Signal UTC":str(stamp),"Last event UTC":stamp,"Age (candles)":0,"Strategy version":"dow-v1","Events":model})
    return out
