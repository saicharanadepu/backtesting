"""Opt-in SMC + price-action confirmation adapters; baseline models untouched."""
import pandas as pd
from smc_monitor import detect
from smc_strategy_registry import STRATEGIES
from btc_price_action import signals

ENHANCED = {
    "SMC04:PA": ("SMC04", ("PA02:early","PA06:early","PA07:early")),
    "SMC07:PA": ("SMC07", ("PA08:early","PA09:early","PA12:early")),
    "SMC10:PA": ("SMC10", ("PA01:early","PA03:early","PA04:early","PA05:early")),
    "SMC12:PA": ("SMC12", ("PA06:early","PA07:early")),
    "SMC18:PA": ("SMC18", ("PA02:early","PA06:early","PA07:early")),
}

def enhanced_detect(window, side, config, htf=None, atr_buffer=.25,
                    max_stop_pct=3., rr=2., confirmation_age=3):
    if config not in ENHANCED or side not in (-1,1):
        raise ValueError("Invalid enhanced SMC configuration")
    if confirmation_age<0 or atr_buffer not in (.1,.25,.5) or min(max_stop_pct,rr)<=0:
        raise ValueError("Invalid risk settings")
    if len(window)<100: return {}
    base, filters=ENHANCED[config]
    out=detect(window,side,STRATEGIES[base][0],htf)
    if "Reference entry" not in out: return {}
    stamp=pd.to_datetime(out.get("Signal UTC"),utc=True,errors="coerce")
    last=pd.to_datetime(window.timestamp.iloc[-1],unit="s",utc=True)
    if pd.isna(stamp) or stamp!=last: return {}
    direction="BUY" if side==1 else "SELL"
    matches=[]
    for key in filters:
        frame=signals(window,key,atr_buffer,max_stop_pct,rr)
        frame=frame[(frame.side==direction)&(frame["index"]>=len(window)-1-confirmation_age)]
        matches.extend(frame.to_dict("records"))
    if not matches: return {}
    match=max(matches,key=lambda x:x["index"])
    entry=float(out["Reference entry"])
    # Preserve both structural invalidations, never tighten arbitrarily.
    stop=min(float(out["Stop"]),match["stop"]) if side==1 else max(float(out["Stop"]),match["stop"])
    risk=side*(entry-stop)
    if not 0<risk<=entry*max_stop_pct/100: return {}
    if entry+side*rr*risk<=0: return {}
    return {**out,"Stop":stop,"TP2":entry+side*rr*risk,
            "Enhanced configuration":config,"PA confirmation":match["configuration"],
            "PA confirmation index":match["index"],"ATR buffer":atr_buffer}
