"""Experimental adaptive policy; thresholds are hypotheses, not validated."""
import numpy as np
import pandas as pd
from local_geometry_entries import simulate_entries

def adaptive_entries(frame,found,rvol_min=1.2,body_min=.5,momentum_min=.25):
    if "volume" not in frame: raise ValueError("Volume required")
    t=frame.timestamp.to_numpy()
    o,h,l,c,v=(frame[k].to_numpy(float) for k in ("open","high","low","close","volume"))
    prev=np.r_[c[:1],c[:-1]]
    atr=pd.Series(np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev)))).shift(1).rolling(14).mean().to_numpy()
    prior=pd.Series(v).shift(1).rolling(20).median().to_numpy()
    ledgers=[]; decisions=[]
    for f in found.to_dict("records"):
        events=[("Early",f["detected_at"],f["side"]),("Breakout",f["breakout_at"],f["breakout_side"]),("Retest",f["retest_at"],f["breakout_side"])]
        events=sorted((e for e in events if pd.notna(e[1]) and pd.notna(e[2]) and e[2] in (-1,1) and e[1]>=f["detected_at"]),key=lambda e:e[1])
        for method,ts,side in events:
            i=int(np.searchsorted(t,ts))
            if i<3 or i>=len(t)-1 or t[i]!=ts or not np.isfinite(atr[i]) or atr[i]<=0 or not np.isfinite(prior[i]) or prior[i]<=0: continue
            rv=v[i]/prior[i]; body=side*(c[i]-o[i])/max(h[i]-l[i],1e-12)
            momentum=side*(c[i]-c[i-3])/atr[i]
            rejection=(c[i]-l[i] if side==1 else h[i]-c[i])/max(h[i]-l[i],1e-12)
            structure=(rejection>=.7 if method=="Early" else body>=body_min)
            accepted=structure and rv>=rvol_min and momentum>=momentum_min
            decisions.append(dict(pattern=f["pattern"],signal_at=ts,side=side,method=method,rvol=rv,body=body,momentum=momentum,accepted=accepted,reason="Confirmed structure, volume and momentum" if accepted else "Confirmation threshold not met"))
            if not accepted: continue
            ledger=simulate_entries(frame,pd.DataFrame([f]))
            ledger=ledger[(ledger.method==method)&(ledger.signal_at==ts)&(ledger.side==side)].copy()
            if ledger.empty: continue
            ledger["selected_method"]=method
            ledger["method"]="Adaptive"
            ledgers.append(ledger)
            break
    return (pd.concat(ledgers,ignore_index=True) if ledgers else pd.DataFrame(),pd.DataFrame(decisions))
