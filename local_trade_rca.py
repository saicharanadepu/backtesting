"""Local research diagnostics; labels are hypotheses, not proven causes."""
def observe(row, bar):
    if not row.get("filled"): return
    e=float(row["entry"]); risk=float(row["risk"])
    if risk<=0:return
    side=1 if row["side"]=="Long" else -1
    favorable=side*(float(bar.high if side==1 else bar.low)-e)/risk
    adverse=-side*(float(bar.low if side==1 else bar.high)-e)/risk
    row["mfe_r"]=max(row.get("mfe_r",0),favorable)
    row["mae_r"]=max(row.get("mae_r",0),adverse)
    row["excursion_note"]="Includes full exit candle; intrabar order unknown"

def diagnose(row):
    tags=[]; evidence={}
    if row.get("status")!="SL": return
    v=row.get("rvol")
    if v is not None and v<1.1:
        tags.append("Weak relative volume"); evidence["rvol"]=v
    regime=row.get("market_regime")
    if (row.get("side")=="Long" and regime=="DOWN") or (row.get("side")=="Short" and regime=="UP"):
        tags.append("Countertrend entry"); evidence["regime"]=regime
    if regime=="SIDEWAYS":tags.append("Sideways market")
    if row.get("entry_method")=="Early":tags.append("Early entry: test confirmation")
    if row.get("same_bar_conflict"):tags.append("Ambiguous intrabar SL/TP")
    if row.get("mfe_r",0)<.25:tags.append("Limited favorable movement")
    row["rca_hypotheses"]=tags or ["Undetermined"]
    row["rca_evidence"]=evidence
    row["rca_status"]="Hypotheses only"
    row["post_stop_bars"]=0

def post_stop(row,bar,step):
    if row.get("status")!="SL" or "post_stop_bars" not in row:return
    if row["post_stop_bars"]>=20 or int(bar.timestamp)<row.get("resolved_at",0):return
    row["post_stop_bars"]+=1
    side=1 if row["side"]=="Long" else -1
    favorable=float(bar.high if side==1 else bar.low)
    if side*(favorable-row["tp2_price"])>=0:
        row["post_stop_target_hit"]=True
        tag="Target reached after stop: test structural buffer"
        if tag not in row["rca_hypotheses"]:row["rca_hypotheses"].append(tag)
