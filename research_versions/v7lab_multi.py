from pathlib import Path
import pandas as pd
from research_versions import v7lab_adaptive
def run(frame,found,step,start,end,tf,report_dir,check_cancel):
    import streamlit as st
    st.caption('Win rate first: fixed structural stop, 0.25 ATR, 2R target, fixed timeframe holding period. Previously examined holdout is not fresh validation.')
    v7lab_adaptive.run(frame,found,step,start,end,tf,report_dir,check_cancel)
def leaderboard(root):
    import streamlit as st
    files=list(Path(root).glob('*/v7lab/v7lab_selected.csv'))
    if files:
        d=pd.concat([pd.read_csv(p) for p in files],ignore_index=True)
        st.dataframe(d,hide_index=True)
        st.download_button('Download win rate results across timeframes',d.to_csv(index=False),'v7lab_selected.csv')
