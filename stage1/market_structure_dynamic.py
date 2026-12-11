"""Phase 1 v1.1: configurable causal structure audit; UTC candle OPEN times."""
import argparse, hashlib, json
from pathlib import Path
import pandas as pd
MAP={"15m":("5min","15min","1h","4h"),"30m":("5min","30min","1h","4h"),"1h":("15min","1h","4h","1D"),"4h":("1h","4h","1D","7D"),"6h":("1h","6h","1D","7D"),"1d":("4h","1D","7D","28D"),"1w":("1D","7D","28D","84D")}
def structure(b,n):
    h=[]; l=[]; rows=[]
    for i,(t,r) in enumerate(b.iterrows()):
        j=i-n; events=[]
        if j>=n:
            w=b.iloc[j-n:i+1]; p=b.iloc[j]
            if p.high==w.high.max() and (w.high==p.high).sum()==1:
                events.append("H" if not h else "HH" if p.high>h[-1] else "LH" if p.high<h[-1] else "EH"); h.append(p.high)
            if p.low==w.low.min() and (w.low==p.low).sum()==1:
                events.append("L" if not l else "HL" if p.low>l[-1] else "LL" if p.low<l[-1] else "EL"); l.append(p.low)
        trend="UNKNOWN"
        if len(h)>=2 and len(l)>=2:
            trend="UP" if h[-1]>h[-2] and l[-1]>l[-2] else "DOWN" if h[-1]<h[-2] and l[-1]<l[-2] else "UNCERTAIN"
        rows.append((t,trend," ".join(events),b.index[j] if events else pd.NaT,h[-1] if h else None,l[-1] if l else None))
    return pd.DataFrame(rows,columns=["available_at","trend","event","pivot_close","last_high","last_low"]).set_index("available_at")
def run(path,out,minutes,tf,n,roles=None):
    raw=pd.read_csv(path); raw.columns=raw.columns.str.lower().str.strip()
    ts=next(c for c in ("timestamp","open_time","datetime","date","time") if c in raw)
    x=raw[ts]; times=pd.to_datetime(x,unit="ms" if x.abs().median()>1e11 else "s",utc=True) if pd.api.types.is_numeric_dtype(x) else pd.to_datetime(x,utc=True)
    b=raw[["open","high","low","close"]].apply(pd.to_numeric,errors="raise"); b.index=pd.DatetimeIndex(times); b=b.sort_index()
    step=pd.Timedelta(minutes=minutes)
    if minutes<1 or n<1 or len(b)==0 or b.index.has_duplicates or b.isna().any().any() or b.index.hasnans: raise ValueError("Invalid input")
    if not (b.index.asi8 % step.value==0).all() or not (b.index.to_series().diff().dropna()==step).all(): raise ValueError("Missing or misaligned source candles; repair data first")
    if not ((b.high>=b[["open","close","low"]].max(axis=1)) & (b.low<=b[["open","close","high"]].min(axis=1)) & (b.low>0) & (b.abs()<float("inf")).all(axis=1)).all(): raise ValueError("Invalid OHLC")
    roles=roles or MAP[tf]; durations=[pd.Timedelta(r) for r in roles]
    if any(d%step for d in durations) or any(a>=z for a,z in zip(durations,durations[1:])): raise ValueError("Roles must be increasing multiples of source interval")
    results={}
    for role,freq,d in zip(("entry","setup","direction","context"),roles,durations):
        g=b.resample(freq,origin=pd.Timestamp("1970-01-05",tz="UTC"),label="right",closed="left")
        bars=g.agg({"open":"first","high":"max","low":"min","close":"last"}); bars=bars[g.size()==d//step]
        if len(bars)<2*n+3: raise ValueError("Insufficient complete bars for "+role)
        s=structure(bars,n)
        for k in (len(bars)//3,2*len(bars)//3):
            pd.testing.assert_frame_equal(s.iloc[:k],structure(bars.iloc[:k],n),check_dtype=False)
        results[role]=s
    aligned=results["entry"].add_prefix("entry_")
    for role in ("setup","direction","context"):
        s=results[role].copy(); s["source_close"]=s.index
        aligned=aligned.join(s.add_prefix(role+"_").reindex(aligned.index,method="ffill"))
        valid=aligned[role+"_source_close"].dropna()
        if not (valid<=valid.index).all(): raise AssertionError("Future candle")
    aligned["allowed_side"]=aligned.direction_trend.map({"UP":"BUY","DOWN":"SELL"}).fillna("WAIT")
    out=Path(out); out.mkdir(parents=True,exist_ok=False)
    for role,s in results.items(): s.to_csv(out/(role+".csv"))
    aligned.to_csv(out/"alignment.csv")
    report={"version":"1.1","status":"AWAITING_MANUAL_VALIDATION","roles":dict(zip(("entry","setup","direction","context"),roles)),"input_sha256":hashlib.sha256(Path(path).read_bytes()).hexdigest(),"pivot":n,"source_minutes":minutes,"start":str(b.index.min()),"end":str(b.index.max()),"prefix_checks":"passed","counts":{r:s.trend.value_counts().to_dict() for r,s in results.items()},"permissions":aligned.allowed_side.value_counts().to_dict()}
    (out/"report.json").write_text(json.dumps(report,indent=2)); print(json.dumps(report,indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser(); p.add_argument("csv"); p.add_argument("--minutes",type=int,required=True); p.add_argument("--tf",choices=MAP,default="15m"); p.add_argument("--roles",nargs=4); p.add_argument("--pivot",type=int,default=2); p.add_argument("--out",required=True); a=p.parse_args(); run(a.csv,a.out,a.minutes,a.tf,a.pivot,a.roles)
