"""Stage artifacts; preserve original research reports and distinguish replay from execution."""
import json, hashlib, zipfile, io
from pathlib import Path
import pandas as pd

def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def save(path,stage,label,status,files):
    path=Path(path); folder=path/'stage_status'; folder.mkdir(exist_ok=True)
    files=sorted(set(Path(p) for p in files if Path(p).is_file()))
    meta=dict(stage=stage,label=label,status=status,files={p.relative_to(path).as_posix():digest(p) for p in files})
    p=folder/f'{stage}.json'; tmp=p.with_suffix('.tmp'); tmp.write_text(json.dumps(meta)); tmp.replace(p)
    return meta

def load(path,stage):
    try:
        m=json.loads((Path(path)/'stage_status'/f'{stage}.json').read_text())
        if m['status'] not in ('Completed','Replay','No qualifying candidates'): return None
        if not all((Path(path)/k).is_file() and digest(Path(path)/k)==v for k,v in m['files'].items()): return None
        return m
    except (OSError,ValueError,KeyError): return None

def bundle(path,m):
    path=Path(path); out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('stage_manifest.json',json.dumps(m,indent=2))
        for name in m['files']: z.write(path/name,name)
    return out.getvalue()

def button(path,m,key):
    import streamlit as st
    st.caption(f"Stage {m['stage']} · {m['label']} · {m['status']}")
    st.download_button('Download stage results',bundle(path,m),f"stage_{m['stage']}.zip",'application/zip',key=key,on_click='ignore')

def summary(root):
    root=Path(root); result={'schema':1,'run':root.name,'stages':[],'note':'Configuration rows are not independent trades. Best rows are descriptive, not validated recommendations.'}
    scope=root/'research_scope.json'
    if scope.exists(): result['scope']=json.loads(scope.read_text())
    for p in sorted(root.rglob('stage_status/*.json')):
        m=json.loads(p.read_text()); path=p.parent.parent; item={k:v for k,v in m.items() if k!='files'}; item['location']=str(path.relative_to(root)); item['reports']=[]
        for name in m['files']:
            if not name.endswith('.csv') or 'trades' in name or 'audit' in name: continue
            try: d=pd.read_csv(path/name)
            except (pd.errors.EmptyDataError,OSError): continue
            r={'file':name,'rows':len(d)}
            if 'net_r' in d:
                n=pd.to_numeric(d.net_r,errors='coerce'); r['profitable_rows']=int(n.gt(0).sum()); r['best']=json.loads(d.loc[n.nlargest(3).index].to_json(orient='records'))
            if 'decision' in d: r['decisions']=d.decision.value_counts().to_dict()
            item['reports'].append(r)
        result['stages'].append(item)
    return json.dumps(result,default=str,separators=(',',':'),allow_nan=False)

def render(root):
    import streamlit as st
    root=Path(root); st.subheader('Stage results and compact analysis')
    for p in sorted(root.rglob('stage_status/*.json')):
        m=json.loads(p.read_text()); path=p.parent.parent
        if m['status'] in ('Completed','Replay','No qualifying candidates'):
            with st.expander(f"{path.relative_to(root)} | Stage {m['stage']} | {m['status']}"):
                button(path,m,'saved_'+str(p))
        else: st.caption(f"{path.relative_to(root)} | Stage {m['stage']} | {m['status']}")
    data=summary(root)
    target=root/'Final_Research_Analysis.json'; tmp=target.with_suffix('.tmp'); tmp.write_text(data,encoding='utf-8'); tmp.replace(target)
    st.download_button('Download Final Research Analysis',data,'Final_Research_Analysis.json','application/json',key='compact_final',on_click='ignore')
