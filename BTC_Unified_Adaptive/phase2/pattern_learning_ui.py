"""Read-only learning view using the last completed geometry scan."""
import streamlit as st
import pandas as pd
import plotly.graph_objects as go

def render():
    st.title("Patterns & Learning")
    st.caption("Explore actual historical formations. Detection is experimental, not a verified trading signal.")
    review=st.session_state.get("geometry_review")
    if review is None or review[0].empty:
        st.info("Complete a pattern scan in Setup to populate this learning library.")
        return
    found,candles=review
    counts=found.groupby("pattern").size().sort_values(ascending=False)
    a,b=st.columns(2)
    a.metric("Detected pattern types",len(counts))
    b.metric("Historical formations",len(found))
    pattern=st.selectbox("Pattern",list(counts.index))
    subset=found[found.pattern==pattern].sort_values("detected_at",ascending=False)
    index=st.selectbox("Historical example",list(range(len(subset))),format_func=lambda i:str(pd.to_datetime(subset.iloc[i].detected_at,unit="s",utc=True)))
    row=subset.iloc[index]
    cutoff=st.radio("Chart view",["At detection","After detection"],horizontal=True)
    start=int(row.start); detected=int(row.detected_at)
    step=int(candles.timestamp.diff().dropna().median())
    end=detected if cutoff=="At detection" else detected+50*step
    frame=candles[(candles.timestamp>=start-10*step)&(candles.timestamp<=end)]
    x=pd.to_datetime(frame.timestamp,unit="s",utc=True)
    fig=go.Figure(go.Candlestick(x=x,open=frame.open,high=frame.high,low=frame.low,close=frame.close,name="BTC"))
    fig.add_vline(x=pd.to_datetime(detected,unit="s",utc=True).timestamp()*1000,line_dash="dash")
    fig.update_layout(template="plotly_white",height=450,xaxis_rangeslider_visible=False)
    st.plotly_chart(fig,use_container_width=True)
    st.write("Detection direction:",{1:"BUY",-1:"SELL",0:"Either direction"}.get(row.side,"Unknown"))
    st.write("Geometry score:",row.get("geometry_score"))
    st.write("Boundary method:",row.get("boundary_method"))
    st.caption("The geometry score describes rule fit, not probability of success. The detection candle must close before an entry.")
    if cutoff=="After detection":
        for field in ("breakout_at","retest_at","strong_retest_at","failure_at"):
            value=row.get(field)
            st.write(field.replace("_"," ").title(),str(pd.to_datetime(value,unit="s",utc=True)) if pd.notna(value) else "Not observed")
        st.caption("These are retrospective observations and must not be used as early-entry confirmations.")
    export=subset.to_csv(index=False)
    st.download_button("Save pattern examples",export,pattern.replace(" ","_")+".csv")
