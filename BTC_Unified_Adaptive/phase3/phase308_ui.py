import io, tempfile, zipfile
from pathlib import Path
import pandas as pd
from phase308_audit import run

def render(st):
    st.subheader('Phase 3.08.1 · Double Top baseline audit')
    st.caption('Uses frozen Phase 3.07 results, not selected candle dates. No strategy tuning. Geometry remains unverified unless reviewed separately.')
    uploaded=st.file_uploader('Optional replacement Phase 3.07 results ZIP',type=['zip'])
    if st.button('Run Double Top audit',type='primary'):
        st.session_state.pop('phase308_audit',None)
        bar=st.progress(0,text='Reading frozen baseline')
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp); source=Path(__file__).with_name('Phase3_07_results.zip')
                if uploaded is not None:
                    source=root/'input.zip';source.write_bytes(uploaded.getvalue())
                bar.progress(25,text='Auditing trades and exit reasons')
                run(source,root/'reports')
                bar.progress(75,text='Packaging audit reports')
                files={p.name:p.read_bytes() for p in (root/'reports').iterdir() if p.is_file()}
                st.session_state['phase308_audit']=files
            bar.progress(100,text='Audit completed')
        except Exception as exc:
            st.exception(exc)
    files=st.session_state.get('phase308_audit')
    if not files:return
    for name in ['frozen_baseline.csv','exit_breakdown.csv','recognition_breakdown.csv','trade_audit.csv','signal_skips.csv']:
        with st.expander(name,expanded=name=='frozen_baseline.csv'):
            st.dataframe(pd.read_csv(io.BytesIO(files[name])))
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for name,data in files.items():z.writestr(name,data)
    st.download_button('Download Phase 3.08 audit results',out.getvalue(),'Phase3_08_results.zip','application/zip')
