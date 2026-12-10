"""Combined chronological replay of independent candidate ledgers."""
import pandas as pd
from trade_execution_policy import enforce
from local_geometry_validation import metrics

def combined_report(buy,sell):
    raw=pd.concat([buy,sell],ignore_index=True)
    if raw.empty:
        return raw,pd.DataFrame(),dict(total_trades=0,closed=0,wins=0,losses=0,breakeven=0,win_pct=0.,loss_pct=0.,net_r=0.,excluded=0)
    # Recompute execution IDs; preserve original independent ledgers.
    raw=raw.drop(columns=["trade_id"],errors="ignore")
    raw=raw.sort_values(["entry_at","signal_at","side","formation_id"],ascending=[True,True,False,True],kind="stable")
    trades,audit=enforce(raw)
    stats=metrics(trades) if not trades.empty else dict(closed=0,wins=0,losses=0,net_r=0.)
    closed=stats["closed"]
    return trades,audit,dict(**stats,total_trades=len(trades),breakeven=closed-stats["wins"]-stats["losses"],excluded=len(raw)-len(trades),independent_total=len(raw))

def proposals_from_failures(evidence):
    if evidence.empty: return []
    # Fixed hypothesis mapping, not a learned predictive model.
    rules=[]
    for flag,rule in (("wide_stop","risk"),("weak_followthrough","acceleration")):
        if flag in evidence and evidence[flag].eq(True).any():
            rules.append(rule)
    return rules
