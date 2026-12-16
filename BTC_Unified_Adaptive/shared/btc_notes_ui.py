"""Separate BTC Notes research workspace."""
import sys
from pathlib import Path
import pandas as pd
import streamlit as st

def render(normalize):
    root=Path(__file__).resolve().parent/"Strategies"
    if str(root) not in sys.path: sys.path.insert(0,str(root))
    from btc_price_action_backtest import ALL_CONFIGS, run_suite
    st.header("BTC Notes — independent research")
    st.caption("47 experimental configurations; existing strategies unchanged.")
    files=st.file_uploader("BTC historical candles (single instrument and interval)",type=["csv","zip","parquet","pq"],accept_multiple_files=True)
    source=st.selectbox("Source candle interval",[60,300,900,1800,3600,14400,86400],format_func=lambda x:f"{x//60} min")
    step=st.selectbox("Entry timeframe",[x for x in [60,300,900,1800,3600,14400,86400] if x>=source and x%source==0],format_func=lambda x:f"{x//60} min")
    htf=st.multiselect("Higher timeframe confirmation",[x for x in [300,900,1800,3600,14400,86400] if x>step and x%source==0],format_func=lambda x:f"{x//60} min")
    selected=st.multiselect("Configurations",ALL_CONFIGS,default=list(ALL_CONFIGS))
    atr=st.selectbox("ATR buffer",[.1,.25,.5],index=1)
    max_stop=st.number_input("Maximum stop distance (%)",min_value=.1,max_value=30.,value=3.)
    rr=st.number_input("Reward/risk",min_value=.5,value=2.)
    rsi=st.checkbox("RSI confirmation")
    liquidity=st.checkbox("Liquidity sweep confirmation")
    fee=st.number_input("Fee per side (%)",min_value=0.,value=.04,format="%.4f")/100
    slip=st.number_input("Slippage per side (%)",min_value=0.,value=.02,format="%.4f")/100
    start=st.date_input("Start date (UTC)",value=None)
    end=st.date_input("End date (UTC, inclusive)",value=None)
    if st.button("Run BTC Notes",disabled=not files or not selected):
        import tempfile
        try:
            with tempfile.TemporaryDirectory() as tmp:
                frames=[]
                for i,f in enumerate(files):
                    p=Path(tmp)/f"{i}{Path(f.name).suffix}"
                    p.write_bytes(f.getvalue()); frames.append(normalize(p))
                raw=pd.concat(frames,ignore_index=True).sort_values("timestamp")
            if raw.timestamp.duplicated().any(): raise ValueError("Overlapping source candles")
            if not raw.timestamp.diff().dropna().eq(source).all(): raise ValueError("Missing candles or wrong source interval")
            if (raw.timestamp%source!=0).any(): raise ValueError("Off-grid candles")
            def aggregate(seconds):
                x=raw.assign(bucket=raw.timestamp//seconds*seconds)
                g=x.groupby("bucket",sort=True)
                a=g.agg(open=("open","first"),high=("high","max"),low=("low","min"),close=("close","last"),volume=("volume","sum"))
                a=a[g.size()==seconds//source].reset_index().rename(columns={"bucket":"timestamp"})
                if not a.timestamp.diff().dropna().eq(seconds).all(): raise ValueError("Incomplete aggregate coverage")
                return a
            data=aggregate(step)
            higher=[(s,aggregate(s)) for s in htf]
            start_ts=int(pd.Timestamp(start,tz="UTC").timestamp()) if start else None
            end_ts=int((pd.Timestamp(end,tz="UTC")+pd.Timedelta(days=1)).timestamp()) if end else None
            if start_ts is not None and end_ts is not None and start_ts>=end_ts: raise ValueError("Invalid dates")
            progress=st.progress(0)
            panel=st.empty()
            reports=[]; trades=[]
            for n,config in enumerate(selected,1):
                report,ledger=run_suite(data,[config],atr_buffer=atr,max_stop_pct=max_stop,rr=rr,rsi=rsi,liquidity=liquidity,htf_frames=higher,entry_seconds=step,fee=fee,slippage=slip,start=start_ts,end=end_ts)
                reports.append(report); trades.append(ledger)
                progress.progress(n/len(selected),text=f"{n}/{len(selected)} configurations")
                panel.dataframe(pd.concat(reports,ignore_index=True),hide_index=True)
                st.session_state["btc_notes_results"]=(pd.concat(reports,ignore_index=True),pd.concat(trades,ignore_index=True))
        except Exception as exc: st.exception(exc)
    if "btc_notes_results" in st.session_state:
        report,ledger=st.session_state["btc_notes_results"]
        st.subheader("Latest saved session results")
        st.dataframe(report,hide_index=True)
        st.download_button("Download summary CSV",report.to_csv(index=False),"btc_notes_summary.csv")
        st.download_button("Download trade ledger CSV",ledger.to_csv(index=False),"btc_notes_trades.csv")
