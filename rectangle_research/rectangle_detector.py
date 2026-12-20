"""Experimental causal rectangle recognition over frozen Phase 1 CSV exports.

Index timestamps are candle CLOSE times. No changes to frozen Phase 1/2.
"""
from dataclasses import dataclass
import argparse
from pathlib import Path
import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Rules:
    min_width_atr: float = 2.0
    max_width_atr: float = 12.0
    touch_atr: float = 0.55
    break_atr: float = 0.25


FIELDS = ["rectangle_id", "at", "event", "side", "setup_kind", "lower",
          "upper", "atr", "prior_15m", "prior_1h", "prior_4h", "rv",
          "momentum_atr", "vwap", "anchor_confirmations", "strategy_id"]


def detect(bars, phase15, phase60, phase240, rules=Rules()):
    """Return immutable events; labels after detection never revise earlier rows.

    Each swing price is consumed on its Phase 1 confirmation row, not its
    historical pivot time. Requires 2 independent alternating reactions per side.
    """
    for q in (bars, phase15, phase60, phase240):
        if not q.index.is_unique or not q.index.is_monotonic_increasing:
            raise ValueError("Expected sorted unique close timestamps")
    if not bars.index.equals(phase15.index):
        raise ValueError("15m candles and Phase 1 timestamp alignment mismatch")
    if not bars.index.to_series().diff().dropna().eq(pd.Timedelta(minutes=15)).all():
        raise ValueError("Missing or irregular 15m candles")
    if not np.isfinite(bars[["open","high","low","close","volume"]]).all().all():
        raise ValueError("Non-finite OHLCV")
    if (bars.volume.lt(0) | bars.high.lt(bars[["open","close","low"]].max(axis=1)) |
        bars.low.gt(bars[["open","close","high"]].min(axis=1))).any():
        raise ValueError("Invalid OHLCV")
    prev = bars.close.shift()
    atr = pd.concat([bars.high-bars.low,(bars.high-prev).abs(),(bars.low-prev).abs()],axis=1).max(axis=1).ewm(span=14, min_periods=14, adjust=False).mean().shift()
    rv = bars.volume / bars.volume.shift().rolling(20).median().replace(0,np.nan)
    typical = (bars.high+bars.low+bars.close)/3
    session = (bars.index-pd.Timedelta(nanoseconds=1)).floor("D")
    vwap = (typical*bars.volume).groupby(session).cumsum()/bars.volume.groupby(session).cumsum().replace(0,np.nan)
    # Strict prior context at anchor and last closed context at signal.
    def trend(q, t, strict=False):
        k=q.index.searchsorted(t, side="left" if strict else "right")-1
        return str(q.trend.iloc[k]) if k>=0 else "unknown"

    anchors=[]; active=None; rows=[]
    def emit(t, kind, side, r, i):
        direction = "bullish" if side==1 else "bearish" if side==-1 else "neutral"
        context_ok = side != 0 and r["prior_1h"]==direction and trend(phase60,t)==direction and trend(phase240,t) not in ({"bearish"} if side==1 else {"bullish"})
        setup_kind = ("continuation" if context_ok and r["prior_15m"]==direction else "other") if side else "unclassified"
        strategy_id = ("RECT-BULL-BR" if side==1 else "RECT-BEAR-BR") if kind=="breakout" and setup_kind=="continuation" else "RECT-FAKEOUT" if kind=="false_breakout" else "RECT-RETEST" if kind=="retest" else ""
        rows.append(dict(strategy_id=strategy_id,rectangle_id=r["id"], at=t,event=kind,side=side,setup_kind=setup_kind,
            lower=r["lower"],upper=r["upper"],atr=float(atr.iloc[i]),prior_15m=r["prior_15m"],
            prior_1h=r["prior_1h"],prior_4h=r["prior_4h"],rv=float(rv.iloc[i]),
            momentum_atr=float((bars.close.iloc[i]-bars.open.iloc[i])/atr.iloc[i]),
            vwap=float(vwap.iloc[i]),anchor_confirmations="|".join(str(x[1]) for x in r["anchors"])))
    for i,(t,c) in enumerate(bars.iterrows()):
        a=atr.iloc[i]
        if not np.isfinite(a) or a<=0: continue
        if active:
            r=active; u,l=r["upper"],r["lower"]; gap=rules.break_atr*a
            if r["break"]:
                side=r["break"]; level=u if side==1 else l
                if side*(c.close-level)<-gap:
                    emit(t,"false_breakout",-side,r,i); active=None; anchors=[]
                elif (c.low<=level+gap if side==1 else c.high>=level-gap) and side*(c.close-level)>gap:
                    emit(t,"retest",side,r,i); active=None; anchors=[]
                elif side*(c.close-level)>=u-l:
                    emit(t,"retest_expired",side,r,i); active=None; anchors=[]
                continue
            side=1 if c.close>u+gap else -1 if c.close<l-gap else 0
            if side:
                r["break"]=side; emit(t,"breakout",side,r,i); continue
            upper_sweep=c.high>u+gap and c.close<u
            lower_sweep=c.low<l-gap and c.close>l
            if upper_sweep != lower_sweep:
                emit(t,"false_breakout",-1 if upper_sweep else 1,r,i); active=None; anchors=[]
            elif upper_sweep and lower_sweep:
                emit(t,"ambiguous_sweep",0,r,i); active=None; anchors=[]
            continue
        # Frozen Phase 1 minor swing prices are emitted on confirmation rows.
        s=phase15.iloc[i]
        events=[(k,t,float(s[f"minor_{k}_price"])) for k in ("high","low") if pd.notna(s[f"minor_{k}_price"])]
        if len(events)!=1: continue
        e=events[0]
        if anchors and anchors[-1][0]==e[0]:
            if (e[2]>anchors[-1][2] if e[0]=="high" else e[2]<anchors[-1][2]): anchors[-1]=e
            continue
        anchors=(anchors+[e])[-4:]
        if len(anchors)<4: continue
        hi=[x[2] for x in anchors if x[0]=="high"]; lo=[x[2] for x in anchors if x[0]=="low"]
        u,l=float(np.median(hi)),float(np.median(lo))
        width=u-l
        if not (rules.min_width_atr*a<=width<=rules.max_width_atr*a and np.ptp(hi)<=rules.touch_atr*a and np.ptp(lo)<=rules.touch_atr*a):
            continue
        first=anchors[0][1]
        history=bars.loc[first:t]
        if history.close.gt(u+rules.break_atr*a).any() or history.close.lt(l-rules.break_atr*a).any(): continue
        active=dict(id=str(t),lower=l,upper=u,anchors=tuple(anchors),
                    prior_15m=trend(phase15,first,True),prior_1h=trend(phase60,first,True),
                    prior_4h=trend(phase240,first,True))
        active["break"]=0
        emit(t,"rectangle_confirmed",0,active,i)
    return pd.DataFrame(rows,columns=FIELDS)


def read(path, timecol):
    q=pd.read_csv(path); q.index=pd.to_datetime(q.pop(timecol),utc=True); return q


def run(report, output, start=None, end=None):
    report=Path(report)
    if not pd.read_csv(report/"issues.csv").empty:
        raise ValueError("Frozen Phase 1 prefix audit failed")
    bars=read(report/"price15.csv","utc_close")
    phases=[read(report/f"bars__{tf}_Q143_quality.csv","timestamp") for tf in (15,60,240)]
    events=detect(bars,*phases)
    if start and not events.empty: events=events[events["at"]>pd.Timestamp(start,tz="UTC")]
    if end and not events.empty: events=events[events["at"]<=pd.Timestamp(end,tz="UTC")+pd.Timedelta(days=1)]
    events.to_csv(output,index=False)
    return events


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report"); parser.add_argument("output")
    parser.add_argument("--start"); parser.add_argument("--end")
    args=parser.parse_args()
    print(run(args.report,args.output,args.start,args.end).event.value_counts().to_string())
