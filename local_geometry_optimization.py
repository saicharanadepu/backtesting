"""Training-only event studies; not portfolio returns or validated strategies."""
import numpy as np
import pandas as pd
from local_geometry_entries import simulate_entries
from local_geometry_validation import metrics

class SimulationCache:
    """Run-local bounded LRU; never share across datasets or date windows."""
    def __init__(self, max_bytes=64*1024*1024):
        from collections import OrderedDict
        self.items=OrderedDict()
        self.max_bytes=max_bytes
        self.bytes=0
        self.hits=0
        self.misses=0

    def get(self,frame,found,buffer,nearest,rr):
        key=(float(buffer),bool(nearest),float(rr))
        if key in self.items:
            self.hits+=1
            self.items.move_to_end(key)
            return self.items[key][0].copy()
        self.misses+=1
        result=simulate_entries(frame,found,buffer=buffer,nearest=nearest,rr=rr)
        size=int(result.memory_usage(index=True,deep=True).sum())
        if size<=self.max_bytes:
            while self.items and self.bytes+size>self.max_bytes:
                _,(_,old)=self.items.popitem(last=False)
                self.bytes-=old
            self.items[key]=(result.copy(),size)
            self.bytes+=size
        return result

def optimize(candles,formations,start,end,progress=None,cache=None,checkpoint=None):
    # Restrict both inputs to training cutoff; preserve pre-period warmup.
    frame=candles[candles.timestamp<end].reset_index(drop=True)
    found=formations[(formations.detected_at>=start)&(formations.detected_at<end)]
    c=frame.close.astype(float)
    movement=c.diff().abs().rolling(20).sum()
    eff=(c-c.shift(20))/movement.where(movement>0)
    regime=pd.Series(np.select([eff>=.25,eff<=-.25],["UP","DOWN"],default="SIDEWAYS"),index=frame.timestamp.to_numpy())
    regime=regime.where(eff.notna().to_numpy(),"UNKNOWN")
    # One-factor experiments around V8 baseline, not a Cartesian grid.
    settings=[("baseline",.25,False,2.)]
    settings += [("stop",b,n,2.) for n in (False,True) for b in (.1,.25,.5,.75,1.) if (b,n)!=(.25,False)]
    settings += [("target",.25,False,rr) for rr in (1.,1.5,3.,4.)]
    rows=[]
    for k,(experiment,buffer,nearest,rr) in enumerate(settings):
        if progress: progress(k,len(settings))
        key=f"opt_{k}"
        saved=checkpoint.load(key) if checkpoint else None
        if saved is not None:
            rows.extend(saved); continue
        offset=len(rows)
        trades=cache.get(frame,found,buffer,nearest,rr) if cache is not None else simulate_entries(frame,found,buffer=buffer,nearest=nearest,rr=rr)
        trades=trades[(trades.signal_at>=start)&(trades.exit_at<end)]
        trades["regime"]=trades.signal_at.map(regime)
        for cap in ((2.,3.,4.,6.,np.inf) if experiment=="stop" else (np.inf,)):
            subset=trades[trades.risk_atr<=cap]
            for market in ("ALL","UP","DOWN","SIDEWAYS","UNKNOWN"):
                selected=subset if market=="ALL" else subset[subset.regime==market]
                for (pattern,method,side),g in selected.groupby(["pattern","method","side"]):
                    m=metrics(g)
                    reason="INSUFFICIENT_TRADES" if m["closed"]<100 else "NONPOSITIVE_NET" if m["net_r"]<=0 else "LOW_PROFIT_FACTOR" if m["profit_factor"]<1.2 else "TRAINING_PASS"
                    rows.append(dict(pattern=pattern,method=method,side=side,market=market,experiment=experiment,buffer_atr=buffer,nearest=nearest,rr=rr,max_risk_atr=cap,**m,qualification=reason))
        if checkpoint: checkpoint.save(key,rows[offset:])
    if progress: progress(len(settings),len(settings))
    return pd.DataFrame(rows)

def confirmation_features(frame):
    c=frame.close.astype(float)
    delta=c.diff()
    gain=delta.clip(lower=0).rolling(14).mean()
    loss=(-delta.clip(upper=0)).rolling(14).mean()
    rsi=100*gain/(gain+loss).where(gain+loss>0)
    prev=c.shift(1)
    atr=pd.concat([frame.high-frame.low,(frame.high-prev).abs(),(frame.low-prev).abs()],axis=1).max(axis=1).rolling(14).mean()
    v=frame.volume.astype(float)
    rv=v/v.shift(1).rolling(20).median().replace(0,np.nan)
    return pd.DataFrame({"rvol":rv.to_numpy(),"rsi":rsi.to_numpy(),"body_atr":((c-frame.open)/atr.replace(0,np.nan)).to_numpy()},index=frame.timestamp.to_numpy())

def filter_confirmations(trades,features,volume=0,momentum="OFF",body=0):
    x=trades if all(col in trades.columns for col in features) else trades.assign(**{col:trades.signal_at.map(features[col]) for col in features})
    keep=pd.Series(True,index=x.index)
    if volume: keep &= x.rvol>=volume
    if momentum=="RSI": keep &= ((x.side==1)&(x.rsi>=55))|((x.side==-1)&(x.rsi<=45))
    if body: keep &= x.body_atr*x.side>=body
    return x.loc[keep]

def adaptive_candidates(candles,formations,report,start,end,progress=None,cache=None,checkpoint=None):
    if report.empty: return pd.DataFrame()
    frame=candles[candles.timestamp<end].reset_index(drop=True)
    found=formations[(formations.detected_at>=start)&(formations.detected_at<end)]
    features=confirmation_features(frame)
    # Include baseline and up to two strongest alternatives per pattern/method/side.
    ranked=report[report.market=="ALL"].copy()
    ranked=ranked[ranked.closed>=100].sort_values(["net_r","profit_factor"],ascending=False)
    keys=["pattern","method","side"]
    picks=pd.concat([ranked.groupby(keys).head(2),ranked[ranked.experiment=="baseline"]]).drop_duplicates(keys+["buffer_atr","nearest","rr","max_risk_atr"])
    rows=[]
    groups=list(picks.groupby(["buffer_atr","nearest","rr"]))
    filters=[(0,"OFF",0)]+[(v,"OFF",0) for v in (1,1.2,1.5,2,3)]+[(0,"RSI",0)]+[(0,"OFF",b) for b in (.25,.5,.75,1)]+[(1.5,"RSI",.5)]
    for i,((buffer,nearest,rr),configs) in enumerate(groups):
        if progress: progress(i,len(groups))
        key=f"adaptive_{i}"
        saved=checkpoint.load(key) if checkpoint else None
        if saved is not None:
            rows.extend(saved); continue
        offset=len(rows)
        trades=cache.get(frame,found,buffer,nearest,rr) if cache is not None else simulate_entries(frame,found,buffer=float(buffer),nearest=bool(nearest),rr=float(rr))
        trades=trades[(trades.signal_at>=start)&(trades.exit_at<end)]
        trades=trades.assign(**{col:trades.signal_at.map(features[col]) for col in features})
        grouped=trades.groupby(keys)
        for cfg in configs.to_dict("records"):
            try: g=grouped.get_group(tuple(cfg[k] for k in keys))
            except KeyError: continue
            g=g[g.risk_atr<=cfg["max_risk_atr"]]
            for v,m,b in filters:
                stats=metrics(filter_confirmations(g,features,v,m,b))
                status="TRAINING_PASS" if stats["closed"]>=100 and stats["net_r"]>0 and stats["profit_factor"]>=1.2 else "INSUFFICIENT_TRADES" if stats["closed"]<100 else "NONPOSITIVE_NET" if stats["net_r"]<=0 else "LOW_PROFIT_FACTOR"
                rows.append(dict({k:cfg[k] for k in keys+["buffer_atr","nearest","rr","max_risk_atr"]},volume_threshold=v,momentum=m,body_atr=b,**stats,qualification=status))
        if checkpoint: checkpoint.save(key,rows[offset:])
    if progress: progress(len(groups),max(1,len(groups)))
    return pd.DataFrame(rows)

class ExperimentCheckpoint:
    """Local trusted JSON checkpoints, scoped by caller to immutable run identity."""
    def __init__(self,folder):
        from pathlib import Path
        self.folder=Path(folder)
        self.folder.mkdir(parents=True,exist_ok=True)
    def load(self,key):
        import json
        try:
            value=json.loads((self.folder/(key+".json")).read_text(encoding="utf-8"))
            return value if isinstance(value,list) else None
        except (OSError,ValueError):
            return None
    def save(self,key,rows):
        import json,uuid
        path=self.folder/(key+".json")
        temp=path.with_name(path.name+"."+uuid.uuid4().hex+".tmp")
        try:
            temp.write_text(json.dumps(rows,default=lambda x:x.item()),encoding="utf-8")
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)
