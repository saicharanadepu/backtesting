from pathlib import Path
import subprocess,sys
import streamlit as st
import pandas as pd

def render(root):
    choices={'Phase 1 + 2':'12','Phase 1 • Market replay':'1','Phase 2 • Recognition':'2','Phase 3 • Entry research':'3','All phases':'all','Demo • all phases':'demo'}
    task=choices[st.radio('Run mode',list(choices))]
    if task=='12' and st.radio('Source',['Included BTC sample • Jan–Mar 2025','Local 1m candles'],horizontal=True).startswith('Included'):task='sample12'
    paths=[]
    if task in ('1','12','all'):
        st.caption('Enter one local 1-minute CSV or ZIP path per line, or leave blank for the Windows file picker.')
        paths=[p.strip().strip('"') for p in st.text_area('Candle files').splitlines() if p.strip()]
    st.caption('Sample and demo replace the latest result pointers. Previous folders remain available. Phase 3 is experimental.')
    if st.button('Run selected',type='primary'):
        with st.spinner('Running research locally…'):
            proc=subprocess.run([sys.executable,str(root/'run.py'),task,*paths],cwd=root,capture_output=True,text=True,errors='replace')
        if proc.returncode:st.error('Run stopped. See log below.')
        else:st.success('Run completed.')
        st.code((proc.stdout+proc.stderr)[-4000:])
    previous=None
    for i,name in [(1,'summary.csv'),(2,'counts.csv'),(3,'summary.csv')]:
        base=root/'results'
        pointer=base/f'latest{i}.txt'
        if not pointer.exists():break
        if pointer.exists():
            folder=base/pointer.read_text().strip()
            import json
            if json.loads((folder/'manifest.json').read_text())['upstream']!=previous:break
            previous=folder.name
            st.subheader(f'Phase {i} • Last successful run')
            st.caption(str(folder))
            st.dataframe(pd.read_csv(folder/name))
            if i==2:
                st.caption('Candidates include context mismatches. Eligible setups are research signals only. Use Pattern review to test recognition.')
                st.download_button('Download setups',(folder/'setups.csv').read_bytes(),'setups.csv')
                st.download_button('Download detections',(folder/'patterns.csv').read_bytes(),'patterns.csv')
