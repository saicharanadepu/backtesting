"""Causal entry features and retrospective failure evidence; not causal attribution."""
import numpy as np
import pandas as pd

def investigate(frame,ledger,audit,end_at,follow=50):
    if ledger.empty: return pd.DataFrame(),pd.DataFrame()
    t=frame.timestamp.to_numpy()
    o,h,l,c=(frame[k].to_numpy(float) for k in ("open","high","low","close"))
    cutoff=int(np.searchsorted(t,end_at))
    rows=[]
    decisions={}
    if not audit.empty:
        for a in audit.to_dict("records"):
            if a.get("accepted")==True:
                decisions[(a.get("formation_id"),a.get("signal_at"),a.get("side"))]=a
    for row in ledger.to_dict("records"):
        if row["status"]=="CENSORED" or not np.isfinite(row["net_r"]) or row["net_r"]>=0: continue
        i=int(np.searchsorted(t,row["entry_at"])); j=int(np.searchsorted(t,row["exit_at"]))
        if i>=cutoff or j>=cutoff or j<i or t[i]!=row["entry_at"] or t[j]!=row["exit_at"]: continue
        side=int(row["side"]); entry=row["entry"]; risk=side*(entry-row["sl"])
        if risk<=0: continue
        # Exclude exit candle: intrabar order unknown.
        favorable=h if side==1 else -l
        adverse=l if side==1 else -h
        mfe=max(0.,float(np.max(favorable[i:j])-side*entry)/risk) if j>i else 0.
        mae=max(0.,float(side*entry-np.min(adverse[i:j]))/risk) if j>i else 0.
        stop=min(cutoff,j+1+follow)
        post=favorable[j+1:stop]
        hit=np.flatnonzero(post>=side*row["tp"])
        recovered=bool(len(hit))
        a=decisions.get((row.get("formation_id"),row["signal_at"],side),{})
        flags={"wide_stop":row.get("risk_atr",0)>4,
               "weak_followthrough":mfe<.5,
               "profit_given_back":mfe>=1.,
               "post_exit_target":recovered,
               "timeout":row["status"]=="TIMEOUT"}
        rows.append(dict(**row,pre_exit_mfe_r=mfe,pre_exit_mae_r=mae,post_exit_bars=len(post),post_exit_complete=len(post)==follow,bars_to_post_target=int(hit[0]+1) if recovered else None,entry_rvol=a.get("rvol"),entry_momentum=a.get("momentum"),entry_body=a.get("body"),entry_regime=a.get("regime"),**flags))
    detail=pd.DataFrame(rows)
    proposals=[]
    rules={"wide_stop":("nearest_structure","Test nearest confirmed pivot and ATR risk caps"),
           "weak_followthrough":("momentum","Test stronger entry momentum thresholds"),
           "profit_given_back":("exit_management","Test delayed profit protection"),
           "post_exit_target":("stop_or_entry_timing","Test retest timing and structural stop buffers"),
           "timeout":("holding_horizon","Test holding horizon and target distance")}
    if not detail.empty:
        for (pattern,side),g in detail.groupby(["pattern","side"]):
            for flag,(family,hypothesis) in rules.items():
                count=int(g[flag].sum())
                if count:
                    proposals.append(dict(pattern=pattern,side=int(side),evidence=flag,affected_losses=count,total_losses=len(g),fraction=count/len(g),experiment=family,hypothesis=hypothesis,status="PROPOSED_NOT_VALIDATED"))
    return detail,pd.DataFrame(proposals)
