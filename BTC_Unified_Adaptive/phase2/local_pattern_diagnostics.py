"""Experimental diagnostics, not proof of pattern accuracy or causal failure."""
import numpy as np
import pandas as pd

def audit_patterns(formations):
    rows=[]
    for name,g in formations.groupby("pattern"):
        rows.append(dict(pattern=name,formations=len(g),
            duplicate_candidates=int(g.get("overlap_candidate",pd.Series(False,index=g.index)).fillna(False).sum()),
            median_geometry_score=g.geometry_score.median(),
            missing_geometry_score=int(g.geometry_score.isna().sum()),
            breakout_count=int(g.breakout_at.notna().sum()),
            retest_count=int(g.retest_at.notna().sum()),
            manual_accuracy="UNVERIFIED"))
    return pd.DataFrame(rows)

def diagnose_trades(candles,trades):
    t=candles.timestamp.to_numpy()
    h,l=(candles[k].to_numpy(float) for k in ("high","low"))
    rows=[]
    for x in trades.to_dict("records"):
        a=int(np.searchsorted(t,x["entry_at"]))
        b=int(np.searchsorted(t,x["exit_at"]))
        risk=abs(x["entry"]-x["sl"])
        if a>=len(t) or b>=len(t) or b<a or risk<=0: continue
        side=x["side"]; entry=x["entry"]
        # Exclude exit candle from excursion to avoid post-exit price contamination.
        fav=h[a:b]-entry if side==1 else entry-l[a:b]
        adv=entry-l[a:b] if side==1 else h[a:b]-entry
        x["mfe_before_exit_r"]=max(0,float(max(fav,default=0)))/risk
        x["mae_before_exit_r"]=max(0,float(max(adv,default=0)))/risk
        x["bars_held"]=b-a+1
        flags=[]
        for n in (5,10,20,50):
            future=h[b+1:b+1+n] if side==1 else l[b+1:b+1+n]
            hit=bool(np.any(future>=x["tp"])) if side==1 else bool(np.any(future<=x["tp"]))
            x[f"target_after_exit_{n}"]=hit if x["status"]=="SL" and len(future)==n else None
        if x["status"]=="SL":
            if x["target_after_exit_20"]: flags.append("POST_STOP_TARGET_REACHED")
            if x["mfe_before_exit_r"]<.25: flags.append("LOW_PRE_EXIT_FOLLOW_THROUGH")
            if x.get("alignment")=="COUNTERTREND": flags.append("COUNTERTREND")
            if x.get("rvol",np.nan)<1: flags.append("LOW_RELATIVE_VOLUME")
        if x["status"]=="TIMEOUT": flags.append("TIME_LIMIT")
        x["diagnostic_flags"]=";".join(flags) or "NO_SPECIFIC_EVIDENCE"
        rows.append(x)
    return pd.DataFrame(rows)
