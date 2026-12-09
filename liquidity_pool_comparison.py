"""Matched event-study comparison; no portfolio or live trading."""
import pandas as pd
import numpy as np
from liquidity_pool_research import detect_pools
from local_geometry_entries import simulate_entries
from local_geometry_validation import metrics

def compare(candles, **settings):
    d=candles.reset_index(drop=True)
    if d.empty: raise ValueError("No candles")
    if not {"timestamp","open","high","low","close"}.issubset(d): raise ValueError("OHLC columns required")
    pools=detect_pools(d,**settings)
    h,l,c=(d[k].to_numpy(float) for k in ("high","low","close"))
    prev=np.r_[c[:1],c[:-1]]
    atr=pd.Series(np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev)))).rolling(14).mean().to_numpy()
    rows=[]
    def event(name,side,i,anchors):
        rows.append(dict(pattern=name,side=side,detected_at=int(d.timestamp.iloc[i]),start=int(d.timestamp.iloc[min(anchors)]),swing_indices=anchors,geometry_score=None,breakout_at=None,breakout_side=None,breakout_strength=None,retest_at=None,strong_retest_at=None))
    for i in range(30,len(d)):
        if not np.isfinite(atr[i]) or atr[i]<=0: continue
        for side,price in ((1,l),(-1,-h)):
            k=i-20+int(np.argmin(price[i-20:i]))
            if price[i]<price[k]<side*c[i]:
                event("Baseline 20 candles",side,i,[k,i])
    for x in pools.to_dict("records"):
        if x["sweep_index"]>=30:
            event("Pool V1",x["side"],x["sweep_index"],x["anchor_indices"]+[x["sweep_index"]])
    trades=simulate_entries(d,pd.DataFrame(rows),fee=.001,slippage=.0005,rr=2,horizon=80,buffer=.25,nearest=False)
    summary=[]
    for name in ("Baseline 20 candles","Pool V1"):
        for side in (1,-1):
            g=trades[(trades.pattern==name)&(trades.side==side)]
            summary.append(dict(detector=name,side="BUY" if side==1 else "SELL",signals=sum(r["pattern"]==name and r["side"]==side for r in rows),**metrics(g)))
    return pd.DataFrame(summary),trades,pools

def render_pool_comparison():
    import streamlit as st
    st.header("Liquidity Sweep Reversal — Pool V1 comparison")
    st.caption("Upload chronological closed OHLC candles for one timeframe. Identical early-entry execution rules, 2R target, 0.25 ATR structural buffer, 80-bar horizon, 0.1% fee and 0.05% slippage per side. Overlapping trades are independent events.")
    tf=st.selectbox("Candle timeframe",["1M","5M","15M","30M","1H","4H","6H","12H","1D","1W"],key="lpc_tf")
    file=st.file_uploader("OHLC CSV",type=["csv"],key="lpc_file")
    pivot=st.selectbox("Pivot strength",[2,3,5],index=1,key="lpc_pivot")
    lookback=st.selectbox("Lookback",[50,100,200],index=1,key="lpc_lookback")
    equal=st.checkbox("Equal pivots only",key="lpc_equal")
    if st.button("Run matched comparison",disabled=file is None,key="lpc_run"):
        try:
            settings=dict(pivot=pivot,lookback=lookback,equal_only=equal)
            summary,trades,pools=compare(pd.read_csv(file),**settings)
            st.session_state["lpc_result"]=(tf,settings,summary,trades,pools)
        except Exception as exc:
            st.session_state.pop("lpc_result",None); st.error(str(exc))
    if "lpc_result" in st.session_state:
        saved_tf,settings,summary,trades,pools=st.session_state["lpc_result"]
        st.write("Last run timeframe:",saved_tf,settings)
        st.dataframe(summary,hide_index=True)
        for label,data in (("summary",summary),("trades",trades),("pools",pools)):
            st.download_button("Download "+label,data.to_csv(index=False),f"pool_v1_{saved_tf}_{label}.csv",key="lpc_"+label)
    st.caption("Research only. Timeframe is user supplied; results are not yet registered or independently validated.")
