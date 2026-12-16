"""Session-selected local or uploaded BTC aggregate trades."""
import hashlib, json, os, tempfile
from pathlib import Path

def render_orderflow_source(storage, repo_root):
    import streamlit as st
    storage=Path(storage); uploads=storage/'uploaded_orderflow'; prefs=storage/'orderflow_settings.json'
    if 'orderflow_dir' not in st.session_state:
        try: st.session_state.orderflow_dir=json.loads(prefs.read_text())['path']
        except (OSError,ValueError,KeyError): st.session_state.orderflow_dir=r'D:\Strategy\dependency_data\OrderFlow' if os.name=='nt' else str(repo_root/'dependency_data'/'OrderFlow')
    st.markdown('**Order Flow Data Source**')
    mode=st.radio('Order flow source',['Server/local path','Upload from computer','Saved uploads','Disabled'],key='orderflow_mode',horizontal=True)
    files=[]
    def scan(root):
        return sorted(p for p in root.rglob('*') if p.is_file() and p.suffix.lower() in ('.csv','.zip')) if root.is_dir() else []
    if mode=='Server/local path':
        root=Path(st.text_input('Order flow file or folder path',key='orderflow_dir')).expanduser()
        files=[root] if root.is_file() and root.suffix.lower() in ('.csv','.zip') else [p for p in scan(root) if 'btcusdt' in p.name.lower() and ('aggtrades' in p.name.lower() or 'trades' in p.name.lower())]
        if files:
            storage.mkdir(parents=True,exist_ok=True); prefs.write_text(json.dumps({'path':str(root.resolve())}))
    elif mode=='Upload from computer':
        for item in st.file_uploader('Upload BTC order flow ZIP or CSV',type=['zip','csv'],accept_multiple_files=True,key='orderflow_upload') or []:
            buf=item.getbuffer(); folder=uploads/hashlib.sha256(buf).hexdigest(); folder.mkdir(parents=True,exist_ok=True); target=folder/Path(item.name).name
            if not target.exists():
                with tempfile.NamedTemporaryFile(dir=folder,delete=False) as f: f.write(buf); temp=Path(f.name)
                try: os.replace(temp,target)
                finally: temp.unlink(missing_ok=True)
            files.append(target)
    elif mode=='Saved uploads':
        options={str(p.relative_to(uploads)):p for p in scan(uploads)}
        files=[options[k] for k in st.multiselect('Saved order flow files',list(options),default=list(options),key='orderflow_saved')]
    files=sorted(set(p.resolve() for p in files))
    storage.mkdir(parents=True,exist_ok=True)
    payload=json.dumps([str(p) for p in files])
    manifest=storage/('orderflow_manifest_'+hashlib.sha256(payload.encode()).hexdigest()+'.json')
    if not manifest.exists():
        with tempfile.NamedTemporaryFile(dir=storage,mode='w',encoding='utf-8',delete=False) as f:
            temp=Path(f.name); f.write(payload)
        try: os.replace(temp,manifest)
        finally: temp.unlink(missing_ok=True)
    os.environ['BTC_ORDERFLOW_MANIFEST']=str(manifest.resolve())
    os.environ.pop('BTC_ORDERFLOW_FILES',None)
    st.caption(f'{len(files)} order flow files selected. Use BTCUSDT aggregate trades from the same market as the candles. Coverage is checked during research.')
    if files: st.caption('Examples: '+', '.join(p.name for p in files[:5]))
    else: st.warning('No order flow selected. Footprint evidence will be unavailable; candle research can continue.')
    return hashlib.sha256(json.dumps([(str(p),p.stat().st_size,p.stat().st_mtime_ns) for p in files]).encode()).hexdigest()
