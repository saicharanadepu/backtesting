"""Compare resolved adaptive PA trades without treating unmatched trades as causal."""
import pandas as pd

def compare_volume(on, off, fee_rate=.0004, slippage=.0002):
    if not 0<=fee_rate<.01 or not 0<=slippage<.01:
        raise ValueError("Invalid cost assumptions")
    def net_r(r):
        if r.get("net_r") is not None:
            return float(r["net_r"])
        entry=float(r["reference_entry"])
        stop=float(r["stop"])
        exit_price=float(r["tp2_price"] if r["status"]=="TP2" else stop)
        side=1 if r["trade_direction"]=="BUY" else -1
        risk=abs(entry-stop)
        if risk<=0: raise ValueError("Invalid structural risk")
        fill=entry*(1+side*slippage)
        close=exit_price*(1-side*slippage)
        return (side*(close-fill)-fee_rate*(abs(fill)+abs(close)))/risk

    def resolved(rows):
        return {r["setup_id"]:r for r in rows if r.get("setup_id") and r.get("status") in ("SL","TP2")}
    a,b=resolved(on),resolved(off)
    def metrics(rows):
        n=len(rows); wins=sum(r["status"]=="TP2" for r in rows.values())
        ordered=sorted(rows.values(),key=lambda r:r.get("signal_close",0))
        values=[net_r(r) for r in ordered]
        equity=peak=drawdown=0.
        for v in values:
            equity+=v
            peak=max(peak,equity)
            drawdown=max(drawdown,peak-equity)
        gross_win=sum(v for v in values if v>0)
        gross_loss=-sum(v for v in values if v<0)
        return dict(trades=n,wins=wins,losses=n-wins,win_rate=100*wins/n if n else None,estimated_net_R=equity,max_drawdown_R=drawdown,profit_factor=gross_win/gross_loss if gross_loss else None)
    breakdown=[]
    for mode,rows in (("ON",a),("OFF",b)):
        for field in ("trade_direction","market_regime","entry_method"):
            for value in sorted({str(r.get(field,"Unknown")) for r in rows.values()}):
                subset={k:r for k,r in rows.items() if str(r.get(field,"Unknown"))==value}
                breakdown.append(dict(Volume=mode,Dimension=field,Group=value,**metrics(subset)))
    details=[]
    for key in sorted(a.keys()|b.keys()):
        x,y=a.get(key),b.get(key)
        label=("Matched" if x and y else "OFF-only loss" if y and y["status"]=="SL" else "OFF-only win" if y else "ON-only")
        details.append(dict(setup_id=key,classification=label,volume_on=x["status"] if x else None,volume_off=y["status"] if y else None,on_entry=x.get("entry_method") if x else None,off_entry=y.get("entry_method") if y else None,direction=(x or y).get("trade_direction"),on_reason=x.get("entry_reason") if x else None,off_reason=y.get("entry_reason") if y else None))
    return {"breakdown":pd.DataFrame(breakdown),"on":metrics(a),"off":metrics(b),"details":pd.DataFrame(details),"off_only_losses":sum(r["classification"]=="OFF-only loss" for r in details),"off_only_wins":sum(r["classification"]=="OFF-only win" for r in details)}

def render_comparison(st,on,off):
    result=compare_volume(on,off)
    st.subheader("Volume confirmation comparison")
    st.dataframe(pd.DataFrame([result["on"],result["off"]],index=["Volume ON","Volume OFF"]))
    c,d=st.columns(2)
    c.metric("OFF-only losing setups",result["off_only_losses"])
    d.metric("OFF-only winning setups",result["off_only_wins"])
    st.caption("Net R uses recorded execution results when available (runner: 0.1% fee and 0.05% slippage per side). Reference-price fallback is estimated.")
    st.caption("Unmatched setups are not proof of filter causality. Compare identical complete date ranges; trade occupancy can differ.")
    st.dataframe(result["details"])
