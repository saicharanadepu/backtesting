"""Human-readable implementation notes; results are loaded separately."""
NOTES=[
  [
    "V3.0",
    "Baseline",
    "Original pattern entry; structural stop + 0.25 ATR; 2R target",
    "Control"
  ],
  [
    "V3.1",
    "Candlestick",
    "Engulfing, rejection wick, star, displacement body",
    "Entry confirmation"
  ],
  [
    "V3.2",
    "Entry timing",
    "Delay 0–4 candles; original stop; reject intervening invalidation",
    "Entry timing"
  ],
  [
    "V3.3",
    "1H structure",
    "Confirmed structure, BOS, CHoCH, sweep and pullback proxies",
    "Structural confirmation"
  ],
  [
    "V3.4",
    "4H context",
    "Confirmed bullish, bearish, mixed, transition and unknown regimes",
    "Market context"
  ],
  [
    "V3.5",
    "Tighter buffer",
    "Original anchor + 0.1 ATR",
    "Stop placement"
  ],
  [
    "V3.6",
    "Nearest pivot",
    "Confirmed nearest pivot + 0.25 ATR; original anchor fallback",
    "Stop placement"
  ],
  [
    "V3.7",
    "Wider buffer",
    "Original anchor + 0.5 ATR",
    "Stop placement"
  ],
  [
    "V3.8",
    "Enhanced entry",
    "Momentum 0.5 ATR/3 bars; displacement 0.7 ATR; sweep within 3 bars; retest only; independent filters",
    "Entry quality"
  ],
  [
    "V3.9",
    "Combinations",
    "Displacement + momentum; displacement or momentum + 0.1 ATR; displacement + 4H mixed",
    "Combination research; delayed entry and candidate replay pending"
  ]
]

NOTES.append(['V4.0','Best candidate portfolio','Freeze qualifying source configurations; independent and combined replay; chronological execution','Source hash required; no automatic promotion'])

def render():
    import streamlit as st
    import pandas as pd
    st.subheader('Version implementation notes')
    st.caption('Implementation history, not evidence of profitability. Original modules remain preserved.')
    d=pd.DataFrame(NOTES,columns=['Version','Research','Implementation','Purpose / limitations'])
    st.dataframe(d,hide_index=True,use_container_width=True)
    st.download_button('Download implementation notes',d.to_csv(index=False),'BTC_version_implementation_notes.csv')
