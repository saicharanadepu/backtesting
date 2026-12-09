"""Capture completed training rows without changing strategy behavior."""
import math
import pandas as pd
from research_registry import ResearchRegistry

METRICS = {"closed","wins","losses","win_pct","loss_pct","net_r","profit_factor","drawdown_r","qualification"}
def clean(v):
    if hasattr(v,"item"): v=v.item()
    if isinstance(v,float):
        if math.isnan(v): return None
        if math.isinf(v): return "infinite" if v>0 else "-infinite"
    return v

def capture_training(report, timeframe, scope, version, registry=None):
    if report.empty: return 0
    registry = registry or ResearchRegistry()
    count=0
    for raw in report.to_dict("records"):
        row={k:clean(v) for k,v in raw.items()}
        side={1:"BUY",-1:"SELL"}.get(row["side"])
        if side is None: raise ValueError("Unknown trade side")
        params={k:v for k,v in row.items() if k not in METRICS and k not in ("pattern","side","timeframe")}
        cid=registry.register(str(row["pattern"]),version,timeframe,side,params)
        run,created=registry.start(cid,scope)
        if not created: continue
        metrics={k:v for k,v in row.items() if k in METRICS}
        metrics["breakeven"]=int(metrics["closed"])-int(metrics["wins"])-int(metrics["losses"])
        metrics["rate_basis"]="nonzero net R outcomes; source win_pct includes breakeven"
        try:
            registry.finish(run["id"],"completed",metrics)
        except Exception:
            registry.finish(run["id"],"failed",{"error":"Result persistence failed"})
            raise
        count+=1
    return count

def frame_digest(frame,found):
    import hashlib
    h=hashlib.sha256()
    for data in (frame,found):
        h.update(str(list(zip(data.columns,map(str,data.dtypes)))).encode())
        # Normalize nested object cells without changing the source frame.
        import json
        def encode_nested(value):
            if isinstance(value, (list, tuple, dict)):
                return "nested:" + json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)
            if isinstance(value, str):
                return "string:" + value
            return value
        normalized=data.copy(deep=False)
        for column in data.select_dtypes(include=["object"]).columns:
            normalized[column]=data[column].map(encode_nested)
        h.update(pd.util.hash_pandas_object(normalized,index=True).values.tobytes())
    return h.hexdigest()
