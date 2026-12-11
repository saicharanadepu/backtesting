"""Stage 1: causal market structure audit. CSV UTC candle OPEN timestamps."""
import argparse, hashlib, json
from pathlib import Path
import pandas as pd

def structure(bars, n=2):
    highs, lows, trend = [], [], "UNKNOWN"
    rows=[]
    for i,(t,r) in enumerate(bars.iterrows()):
        j=i-n
        event=""
        if j>=n:
            w=bars.iloc[j-n:i+1]
            p=bars.iloc[j]
            if p.high==w.high.max() and (w.high==p.high).sum()==1:
                highs.append(float(p.high)); event="HH" if len(highs)>1 and highs[-1]>highs[-2] else "LH" if len(highs)>1 and highs[-1]<highs[-2] else "H"
            if p.low==w.low.min() and (w.low==p.low).sum()==1:
                lows.append(float(p.low)); event+=(" " if event else "")+("HL" if len(lows)>1 and lows[-1]>lows[-2] else "LL" if len(lows)>1 and lows[-1]<lows[-2] else "L")
        if len(highs)>=2 and len(lows)>=2:
            if highs[-1]>highs[-2] and lows[-1]>lows[-2]: trend="UP"
            elif highs[-1]<highs[-2] and lows[-1]<lows[-2]: trend="DOWN"
            else: trend="UNCERTAIN"
        rows.append((t,trend,event,bars.index[j] if event else pd.NaT,highs[-1] if highs else None,lows[-1] if lows else None))
    return pd.DataFrame(rows,columns=["available_at","trend","event","pivot_close","last_high","last_low"]).set_index("available_at")

def run(path,out,minutes,n):
    raw=pd.read_csv(path); raw.columns=raw.columns.str.lower().str.strip()
    ts=next(c for c in ["timestamp","open_time","datetime","date","time"] if c in raw)
    x=raw[ts]
    if pd.api.types.is_numeric_dtype(x):
        unit="ms" if x.abs().median()>1e11 else "s"
        times=pd.to_datetime(x,unit=unit,utc=True)
    else: times=pd.to_datetime(x,utc=True)
    b=raw[["open","high","low","close"]].apply(pd.to_numeric,errors="raise")
    b.index=pd.DatetimeIndex(times); b=b.sort_index()
    assert minutes in (1,5,15) and n>=1
    assert len(b)>0 and not b.index.has_duplicates and not b.isna().any().any()
    assert (b.index.asi8 % (minutes*60*10**9)==0).all()
    assert ((b.high>=b[["open","close","low"]].max(axis=1)) & (b.low<=b[["open","close","high"]].min(axis=1)) & (b.low>0)).all()
    out=Path(out); out.mkdir(parents=True,exist_ok=False)
    results={}
    for m in (15,60,240):
        g=b.resample(f"{m}min",label="right",closed="left")
        bars=g.agg({"open":"first","high":"max","low":"min","close":"last"})
        bars=bars[g.size()==m//minutes]
        s=structure(bars,n)
        # Prefix invariance: rerun truncated data and compare every prior row.
        for k in sorted(set([len(bars)//3,2*len(bars)//3])):
            if k: pd.testing.assert_frame_equal(s.iloc[:k],structure(bars.iloc[:k],n))
        s.to_csv(out/f"structure_{m}m.csv")
        results[m]=s
    aligned=results[15].add_prefix("15m_")
    for m in (60,240):
        aligned=aligned.join(results[m].add_prefix(f"{m}m_").reindex(aligned.index,method="ffill"))
    aligned["allowed_side"]=aligned["60m_trend"].map({"UP":"BUY","DOWN":"SELL"}).fillna("WAIT")
    aligned.to_csv(out/"alignment.csv")
    report={"stage":1,"status":"AWAITING_MANUAL_VALIDATION","input_sha256":hashlib.sha256(Path(path).read_bytes()).hexdigest(),"pivot_bars":n,"source_minutes":minutes,"start":str(b.index.min()),"end":str(b.index.max()),"prefix_checks":"passed","counts":{str(m):s.trend.value_counts().to_dict() for m,s in results.items()},"allowed_side":aligned.allowed_side.value_counts().to_dict(),"missing_source_bars":int((b.index.max()-b.index.min()).total_seconds()//(minutes*60)+1-len(b))}
    (out/"report.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser(); p.add_argument("csv"); p.add_argument("--minutes",type=int,required=True); p.add_argument("--out",required=True); p.add_argument("--pivot",type=int,default=2); a=p.parse_args(); run(a.csv,a.out,a.minutes,a.pivot)
