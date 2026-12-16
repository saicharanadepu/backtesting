"""Local trusted cache; do not import cache files from other machines."""
import hashlib, os, tempfile, sys
from pathlib import Path
import pandas as pd
import numpy as np
from phase121 import detect

def fingerprint():
    h=hashlib.sha256()
    for p in sorted(Path(__file__).parent.rglob('*.py')):
        h.update(str(p.relative_to(Path(__file__).parent)).encode()); h.update(p.read_bytes())
    h.update(repr((sys.version,pd.__version__,np.__version__)).encode())
    return h.hexdigest()

def cached_context(b,method,revision,context):
    h=hashlib.sha256(repr((revision,method,list(b.columns),list(map(str,b.dtypes)),str(b.index.dtype))).encode())
    h.update(pd.util.hash_pandas_object(b,index=True).to_numpy().tobytes())
    root=Path.home()/'.btc_backtesting'/'v12441_context'; root.mkdir(parents=True,exist_ok=True)
    path=root/(h.hexdigest()+'.pkl')
    if path.exists():
        try: return pd.read_pickle(path)
        except Exception: pass
    x=context(b,detect(b,method))
    fd,tmp=tempfile.mkstemp(dir=root,suffix='.tmp'); os.close(fd)
    try:
        x.to_pickle(tmp); os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
    return x
