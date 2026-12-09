import hashlib
import pandas as pd

def enforce(trades):
    if trades.empty: return trades.copy(),pd.DataFrame()
    ordered=trades.sort_values(["entry_at","signal_at","formation_id"],kind="stable")
    seen=set(); active_until=None; accepted=[]; audit=[]
    for row in ordered.to_dict("records"):
        key=tuple(row[k] for k in ("side","signal_at","entry_at","entry","sl","tp"))
        trade_id=hashlib.sha256(repr(key).encode()).hexdigest()
        reason="executed"
        if key in seen: reason="duplicate_signal"
        elif active_until is not None and row["entry_at"]<=active_until: reason="position_active"
        seen.add(key)
        if reason=="executed":
            row["trade_id"]=trade_id
            accepted.append(row)
            active_until=row["exit_at"] if pd.notna(row["exit_at"]) and row["status"]!="CENSORED" else float("inf")
        audit.append(dict(formation_id=row["formation_id"],signal_at=row["signal_at"],side=row["side"],trade_id=trade_id,execution_status=reason))
    return pd.DataFrame(accepted,columns=list(trades.columns)+["trade_id"]),pd.DataFrame(audit)
