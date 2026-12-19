"""Audit snapshot alignment independently with binary search and timestamps."""
import argparse,zipfile
from pathlib import Path
import pandas as pd
from regime_filter import regime_ok,MODES
p=argparse.ArgumentParser();p.add_argument('--replay',required=True);a=p.parse_args()
root=Path(__file__).resolve().parent
with zipfile.ZipFile(a.replay) as z:
    frames={tf:pd.read_csv(z.open(f'bars__{tf}_Q143_quality.csv'),usecols=['timestamp','trend','dow','movement','range_state','conflict172']) for tf in (60,240)}
for f in frames.values():f['timestamp']=pd.to_datetime(f.timestamp,utc=True)
n=0
for cid,pattern,side in [('BF-L01','Bull Flag Continuation',1),('BEF-L01','Bear Flag Continuation',-1),('DB-L01','Double Bottom',1)]:
    d=pd.read_csv(root/'results'/f'{cid}_regime_decisions.csv')
    for r in d.to_dict('records'):
        stamp=pd.Timestamp(r['detected_at']);rows={}
        for tf,f in frames.items():
            j=f.timestamp.searchsorted(stamp,side='right')-1
            if j>=0 and stamp-f.timestamp.iloc[j]<=pd.Timedelta(minutes=tf-1):
                snap=f.iloc[j].to_dict(); assert snap['timestamp']<=stamp
                for k in ('trend','dow','movement','range_state','conflict172'): assert snap[k]==r[f'{tf}_{k}']
                rows[tf]=snap
            else:rows[tf]={}
        for mode in MODES:assert regime_ok(pattern,side,mode,rows[60],rows[240])==r[mode]
        n+=1
print(f'PASS: {n} signals, independent latest-closed snapshot lookup and all three gate decisions; upstream Phase 1 exports assumed causal.')
