"""Offline structural exit planner. Supply closed OHLCV ending at signal close.
Daily/weekly inputs must be independently closed and timestamped at bar close.
No exchange calls or ledger mutations.
"""
import math
import pandas as pd

def plan_exits(bars, entry, side, invalidation, *, signal_close, daily=None,
               weekly=None, zones=(), fee=.001, slippage=.0005, buffer=.2):
    def reject(reason):
        return {"accepted": False, "reason": reason, "version": "liquidity-v1"}
    if side not in (1,-1) or not all(math.isfinite(x) for x in (entry,invalidation,fee,slippage,buffer)) or entry<=0 or invalidation<=0 or min(fee,slippage,buffer)<0 or max(fee,slippage)>=1:
        return reject("Invalid inputs")
    if side*(entry-invalidation)<=0:
        return reject("Invalid structural anchor")
    def closed(frame):
        if frame is None: return None
        return frame.loc[frame.close_time<=signal_close].sort_values("close_time").drop_duplicates("close_time")
    d=closed(bars)
    if d is None or len(d)<20: return reject("Insufficient closed candles")
    h,l,c=d.high,d.low,d.close
    if not all(math.isfinite(float(x)) and x>0 for x in list(h)+list(l)+list(c)) or (h<l).any():
        return reject("Invalid OHLC")
    atr=float(pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1).tail(14).mean())
    if not math.isfinite(atr) or atr<=0: return reject("Invalid ATR")
    tol=.15*atr
    anchors=[invalidation]
    for lo,hi in zones:
        if 0<lo<=hi and side*(entry-(lo if side==1 else hi))>0:
            anchors.append(lo if side==1 else hi)
    anchor=min(anchors) if side==1 else max(anchors)
    stop=anchor-side*buffer*atr
    if stop<=0: return reject("Invalid stop")
    pools=[]
    series=list(h if side==1 else l)
    piv=[]
    for i in range(2,len(series)-2):
        p=float(series[i])
        if all(side*(p-series[j])>0 for j in range(i-2,i+3) if j!=i):
            piv.append((i,p))
    for i,p in piv:
        equal=any(j<i and abs(q-p)<=tol for j,q in piv)
        swept=any(side*(x-p)>=0 for x in series[i+1:])
        pools.append({"price":p,"kind":"equal highs/lows" if equal else "internal swing","swept":swept})
    for frame,label in ((daily,"previous day"),(weekly,"previous week")):
        f=closed(frame)
        if f is None or f.empty: continue
        row=f.iloc[-1]; p=float(row.high if side==1 else row.low)
        later=d.loc[d.close_time>row.close_time]
        # Without continuous coverage since the reference close, do not certify unswept.
        covered=bool(len(d)>1 and d.close_time.iloc[0]<=row.close_time)
        swept=any(side*(x-p)>=0 for x in (later.high if side==1 else later.low))
        pools.append({"price":p,"kind":label+" external","swept":swept if covered else None})
    candidates=[]
    for pool in sorted(pools,key=lambda p:side*p["price"]):
        p=pool["price"]
        if pool["swept"] is not False or side*(p-entry)<=0: continue
        if candidates and abs(p-candidates[-1]["price"])<=tol: continue
        candidates.append(pool)
    fill=entry*(1+side*slippage)
    stop_fill=stop*(1-side*slippage)
    risk=side*(fill-stop_fill)+fee*(fill+stop_fill)
    def rr(p):
        exit_fill=p*(1-side*slippage)
        return (side*(exit_fill-fill)-fee*(fill+exit_fill))/risk
    if len(candidates)<3: return reject("Fewer than three distinct unswept pools")
    # Keep nearest pool as TP1; choose first subsequent pool meeting net 2R as TP2.
    k=next((i for i in range(1,len(candidates)-1) if rr(candidates[i]["price"])>=2),None)
    if k is None or rr(candidates[0]["price"])<=0: return reject("Insufficient net structural reward")
    targets=[dict(p,net_rr=rr(p["price"])) for p in (candidates[0],candidates[k],candidates[k+1])]
    return {"accepted":True,"version":"liquidity-v1","entry":entry,"stop":stop,"stop_anchor":anchor,"atr":atr,"targets":targets,"pools":pools,"risk_per_unit":risk}
