"""Recognition audit only: legacy catalog plus experimental flag challengers."""
import pandas as pd
from local_price_action import SCENARIOS
from local_pattern_geometry import scan_geometry
from phase2_recognition import detect, metrics

FIELDS=['pattern','detected_at','start','end','side','swing_timestamps','geometry_score']
def scan(b,progress=None):
    d=b.copy(); d['timestamp']=b.index.asi8//10**9
    q=scan_geometry(d,progress=progress)[FIELDS].copy()
    for k in ['detected_at','start','end']: q[k]=pd.to_datetime(q[k],unit='s',utc=True)
    q['model']='Legacy geometry'
    parts=[q]
    for side,name in [(1,'Bull Flag Continuation'),(-1,'Bear Flag Continuation')]:
        x=b if side==1 else pd.DataFrame(dict(open=-b.open,high=-b.low,low=-b.high,close=-b.close),index=b.index)
        f=detect(x,progress or (lambda n,t:None)).rename(columns={'pole_start':'start','flag_end':'end'})
        f['pattern']=name; f['side']=side; f['model']='Flag challenger'; f['swing_timestamps']=None; f['geometry_score']=None
        parts.append(f)
    return pd.concat(parts,ignore_index=True).sort_values(['detected_at','pattern','model']).reset_index(drop=True)

def summary(d,labels):
    rows=[]
    for pattern in SCENARIOS:
        for model in ['Legacy geometry']+(['Flag challenger'] if pattern in ('Bull Flag Continuation','Bear Flag Continuation') else []):
            q=d[(d.pattern==pattern)&(d.model==model)]; l=labels[(labels.pattern==pattern)&(labels.model==model)]
            rows.append(dict(pattern=pattern,model=model,candidates=len(q),**metrics(l)))
    return pd.DataFrame(rows)
