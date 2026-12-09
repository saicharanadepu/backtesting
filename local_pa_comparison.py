"""Compare resolved adaptive PA trades without treating unmatched trades as causal."""
import pandas as pd

def compare_volume(on, off):
    def resolved(rows):
        return {r["setup_id"]:r for r in rows if r.get("setup_id") and r.get("status") in ("SL","TP2")}
    a,b=resolved(on),resolved(off)
    def metrics(rows):
        n=len(rows); wins=sum(r["status"]=="TP2" for r in rows.values())
        return dict(trades=n,wins=wins,losses=n-wins,win_rate=100*wins/n if n else None)
    details=[]
    for key in sorted(a.keys()|b.keys()):
        x,y=a.get(key),b.get(key)
        label=("Matched" if x and y else "OFF-only loss" if y and y["status"]=="SL" else "OFF-only win" if y else "ON-only")
        details.append(dict(setup_id=key,classification=label,volume_on=x["status"] if x else None,volume_off=y["status"] if y else None,on_entry=x.get("entry_method") if x else None,off_entry=y.get("entry_method") if y else None,direction=(x or y).get("trade_direction"),on_reason=x.get("entry_reason") if x else None,off_reason=y.get("entry_reason") if y else None))
    return {"on":metrics(a),"off":metrics(b),"details":pd.DataFrame(details),"off_only_losses":sum(r["classification"]=="OFF-only loss" for r in details),"off_only_wins":sum(r["classification"]=="OFF-only win" for r in details)}

def render_comparison(st,on,off):
    result=compare_volume(on,off)
    st.subheader("Volume confirmation comparison")
    st.dataframe(pd.DataFrame([result["on"],result["off"]],index=["Volume ON","Volume OFF"]))
    c,d=st.columns(2)
    c.metric("OFF-only losing setups",result["off_only_losses"])
    d.metric("OFF-only winning setups",result["off_only_wins"])
    st.caption("Unmatched setups are not proof of filter causality. Compare identical complete date ranges; trade occupancy can differ.")
    st.dataframe(result["details"])
