"""Local, versioned candle cache. No network or Git writes."""
import hashlib
import json
import os
import tempfile
import zipfile
import shutil
from pathlib import Path
import pandas as pd

def load_cached(paths, normalize, cache_dir, progress=lambda n,total: None, rebuild=False):
    root=Path(cache_dir)
    root.mkdir(parents=True, exist_ok=True)
    frames=[]
    for i,p in enumerate(paths,1):
        p=Path(p).resolve()
        stat=p.stat()
        key=hashlib.sha256(json.dumps(["v1",str(p),stat.st_size,stat.st_mtime_ns]).encode()).hexdigest()
        dest=root/(key+".parquet")
        if dest.exists() and not rebuild:
            frame=pd.read_parquet(dest)
        else:
            pieces=[]
            if p.suffix.lower()==".zip":
                with zipfile.ZipFile(p) as z, tempfile.TemporaryDirectory() as tmp:
                    members=[m for m in z.infolist() if not m.is_dir() and m.filename.lower().endswith((".csv",".zip",".parquet",".pq")) and not Path(m.filename).name.startswith("._")]
                    if not members: raise ValueError(f"No candle archives in {p}")
                    for j,m in enumerate(members):
                        target=Path(tmp)/(str(j)+Path(m.filename).suffix.lower())
                        with z.open(m) as src,target.open("wb") as out: shutil.copyfileobj(src,out)
                        if target.suffix==".zip":
                            with zipfile.ZipFile(target) as inner:
                                for k,member in enumerate(inner.infolist()):
                                    if member.is_dir() or not member.filename.lower().endswith(".csv"): continue
                                    csv=Path(tmp)/f"{j}-{k}.csv"
                                    with inner.open(member) as src,csv.open("wb") as out: shutil.copyfileobj(src,out)
                                    pieces.append(normalize(csv))
                        else: pieces.append(normalize(target))
            else: pieces.append(normalize(p))
            if not pieces: raise ValueError(f"No candles in {p}")
            frame=pd.concat(pieces,ignore_index=True).sort_values("timestamp").drop_duplicates("timestamp").reset_index(drop=True)
            with tempfile.NamedTemporaryFile(dir=root,suffix=".parquet",delete=False) as f: temp=Path(f.name)
            try:
                frame.to_parquet(temp,index=False)
                os.replace(temp,dest)
            finally: temp.unlink(missing_ok=True)
        frames.append(frame)
        progress(i,len(paths))
    if not frames: raise ValueError("No candle files selected")
    return pd.concat(frames,ignore_index=True).sort_values("timestamp").drop_duplicates("timestamp").reset_index(drop=True)
