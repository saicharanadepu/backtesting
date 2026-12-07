import json
from pathlib import Path
import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title='BTC V3 Research',layout='wide')
st.title('BTCUSDT Walk-Forward Research V3')
st.caption('Historical research only — not live trading signals')
root=Path('results_v3')
if not (root/'summary.json').exists():
    st.warning('Run engine_v3.py first.')
    st.stop()
s=json.loads((root/'summary.json').read_text())
folds=pd.read_csv(root/'folds.csv')
st.subheader('Unseen-period performance')
st.dataframe(folds,use_container_width=True)
a,b,c=st.columns(3)
a.metric('Out-of-sample folds',len(folds))
b.metric('Total test trades',int(folds.trades.sum()))
c.metric('Positive folds',int((folds.return_pct>0).sum()))
e=pd.read_csv(root/'equity.csv')
e['time']=pd.to_datetime(e.time,utc=True)
st.plotly_chart(px.line(e,x='time',y='equity',color='fold',title='Equity by independent fold'),use_container_width=True)
e['drawdown']=e.groupby('fold').equity.transform(lambda v:v/v.cummax()-1)
st.plotly_chart(px.line(e,x='time',y='drawdown',color='fold',title='Drawdown by fold'),use_container_width=True)
st.subheader('Historical decisions')
signals=pd.read_csv(root/'signals.csv')
choice=st.selectbox('Show',['BUY','SHORT','NO TRADE','ALL'])
if choice!='ALL':signals=signals[signals.decision==choice]
st.dataframe(signals.tail(500),use_container_width=True)
st.download_button('Export displayed decisions',signals.to_csv(index=False),'btc_v3_decisions.csv')
st.subheader('Optimized parameters (selected on validation only)')
for f in s['folds']:
    with st.expander('Fold '+str(f['fold'])):st.json(f['best_params'])
st.subheader('Caveats')
for w in s['warnings']:st.warning(w)
