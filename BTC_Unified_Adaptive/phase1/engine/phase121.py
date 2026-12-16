"""Causal swing research. No trading or order flow dependencies."""
import numpy as np
import pandas as pd
from concurrent.futures import ThreadPoolExecutor
from phase120 import bars
from phase1_ui import structure
from phase1_hierarchy import compute

METHODS=('A_baseline','B_fractal','C_atr','D_percent','E_displacement','F_hybrid')
TIMEFRAMES=(5,15,30,60,240,360,480,1440,10080)
LABELS=dict(zip(TIMEFRAMES,("5M","15M","30M","1H","4H","6H","8H","1D","1W")))

def swing_bars(m,tf):
    if tf!=10080: return bars(m,tf)
    g=m.resample("10080min",origin=pd.Timestamp("1970-01-05",tz="UTC"),closed="left",label="right")
    return g.agg({"open":"first","high":"max","low":"min","close":"last","volume":"sum"}).loc[g.size().eq(tf)]

COLS=['pivot_close','confirmed_at','side','price','scale','strength_atr','delay_bars','classification']
def detect(b,method,progress=None):
    if method==METHODS[0]:
        x=compute(structure(b,2))[0].copy(); x['scale']=x.scale.map({'external':'major','internal':'minor'}); x['strength_atr']=np.nan
    elif method.startswith(("O_","P_")):
        from phase121_recovery9 import detect as recovery9_detect
        x=recovery9_detect(b,method,progress)
    elif method.startswith(("M_","N_")):
        from phase121_recovery8 import detect as recovery8_detect
        x=recovery8_detect(b,method,progress)
    elif method.startswith("L_"):
        from phase121_recovery import detect as recovery_detect
        x=recovery_detect(b,progress)
    elif method.startswith("K_"):
        from phase121_structure import detect as structural_detect
        x=structural_detect(b,progress)
    elif method.startswith(("I_","J_")):
        from phase121_quality import detect as quality_detect
        x=quality_detect(b,method,progress)
    elif method.startswith(("G_","H_")):
        from phase121_adaptive import detect as adaptive_detect
        x=adaptive_detect(b,method,progress)
    else:
        h,l,c=(b[k].to_numpy() for k in ('high','low','close')); idx=b.index
        atr=pd.concat([b.high-b.low,(b.high-b.close.shift()).abs(),(b.low-b.close.shift()).abs()],axis=1).max(axis=1).rolling(14).mean().to_numpy(); rows=[]
        for scale,w,m,p in [('minor',2,1.,.003),('major',5,2.5,.01)]:
            for i in range(max(w,14),len(b)-w):
                if progress and i%2000==0: progress(f"{scale}: {i:,}/{len(b):,} candles")
                for side,v,opp,sign in [('high',h,l,1),('low',l,h,-1)]:
                    a=sign*v[i]; left=sign*v[i-w:i]; right=sign*v[i+1:i+w+1]
                    if not (a>left.max() and a>=right.max()): continue
                    strength=min(a-(sign*opp[i-w:i+1]).min(),a-(sign*opp[i+1:i+w+1]).min()); ratio=strength/atr[i] if atr[i]>0 else 0
                    displacement=sign*(v[i]-c[i+w]); ok={'B_fractal':True,'C_atr':ratio>=m,'D_percent':strength>=p*abs(v[i]),'E_displacement':displacement>=m*atr[i],'F_hybrid':ratio>=m and displacement>=.5*m*atr[i] and strength>=.5*p*abs(v[i])}[method]
                    if ok: rows.append((idx[i],idx[i+w],side,v[i],scale,ratio))
        x=pd.DataFrame(rows,columns=COLS[:6])
    if x.empty:
        return pd.DataFrame({k:pd.Series(dtype="datetime64[ns, UTC]" if k in ("pivot_close","confirmed_at") else "object") for k in COLS})
    x=x.sort_values(['confirmed_at','pivot_close','scale','side']).reset_index(drop=True); x['delay_bars']=(b.index.get_indexer(x.confirmed_at)-b.index.get_indexer(x.pivot_close)); prev=x.groupby(['scale','side']).price.shift(); diff=x.price-prev; x['classification']=np.select([prev.isna(),diff.abs()<=x.price.abs()*.0001,(x.side=='high')&(diff>0),(x.side=='high')&(diff<0),(x.side=='low')&(diff>0)],['INITIAL','EQUAL','HH','LH','HL'],default='LL'); return x[COLS]

def run(data,start,end,progress=print,adaptive=False,quality=False,structural=False,recovery=False,recovery8=False,recovery9=False,timeframes=TIMEFRAMES):
    from phase121_adaptive import METHODS as EXTRA, diagnostics
    methods=METHODS+EXTRA if adaptive else METHODS
    if quality:
        from phase121_quality import METHODS as QUALITY
        methods=METHODS+EXTRA+QUALITY
    if structural:
        from phase121_structure import METHOD
        methods=METHODS+EXTRA+QUALITY+(METHOD,)
    if recovery:
        from phase121_recovery import METHOD as RECOVERY
        methods=methods+(RECOVERY,)
    if recovery8:
        from phase121_recovery8 import METHODS as RECOVERY8
        methods=methods+RECOVERY8
    if recovery9:
        from phase121_recovery9 import METHODS as RECOVERY9
        methods=methods+RECOVERY9
    timeframes=tuple(dict.fromkeys(timeframes))
    if not timeframes or any(tf not in TIMEFRAMES for tf in timeframes): raise ValueError("Select supported timeframes")
    total=len(timeframes)*len(methods)
    progress("Validating minute candles")
    m=data[['timestamp','open','high','low','close','volume']].sort_values('timestamp'); m=m[(m.timestamp>=start.timestamp()-180*86400)&(m.timestamp<end.timestamp())].copy()
    if m.empty or m.timestamp.iloc[0]>start.timestamp() or m.timestamp.iloc[-1]!=end.timestamp()-60 or not m.timestamp.diff().dropna().eq(60).all(): raise ValueError('Continuous 1-minute candles required')
    if not np.isfinite(m.to_numpy()).all() or (m.low<=0).any() or (m.high<m[['open','close','low']].max(axis=1)).any() or (m.low>m[['open','close','high']].min(axis=1)).any(): raise ValueError('Invalid candles')
    m.index=pd.to_datetime(m.pop('timestamp'),unit='s',utc=True); frames={}
    for tf in timeframes:
        progress(f"Preparing {tf}M candles"); frames[tf]=swing_bars(m,tf)
        if len(frames[tf])<31 or not (frames[tf].index>start).any(): raise ValueError(f"{LABELS[tf]}: insufficient complete candles; select a longer date range or deselect this timeframe")
    del m
    from queue import Queue, Empty
    from concurrent.futures import wait, FIRST_COMPLETED
    messages=Queue()
    def job(tf,method):
        b=frames[tf]; label=f"{tf}M {method}"; messages.put(label+" started")
        x=detect(b,method,lambda msg:messages.put(label+" "+msg)); cut=len(b)//2
        messages.put(label+" validating causal prefix")
        if cut>30:
            y=detect(b.iloc[:cut],method); pd.testing.assert_frame_equal(x[x.confirmed_at<=b.index[cut-1]].reset_index(drop=True),y,check_dtype=False)
        return x[(x.confirmed_at>start)&(x.confirmed_at<=end)].assign(tf=tf,method=method)
    results=[]
    with ThreadPoolExecutor(max_workers=2) as pool:
        from concurrent.futures import as_completed
        futures={pool.submit(job,tf,method):(tf,method) for tf in frames for method in methods}
        pending=set(futures)
        while pending:
            done,pending=wait(pending,timeout=1,return_when=FIRST_COMPLETED)
            while True:
                try: progress(messages.get_nowait())
                except Empty: break
            for f in done:
                results.append(f.result()); progress(f"{len(results)}/{total}: {futures[f]} complete; prefix check passed")
            if not done: progress(f"{len(results)}/{total} completed; workers active: {min(2,len(pending))}")
    x=pd.concat(results,ignore_index=True).sort_values(['tf','method','confirmed_at','pivot_close','scale','side']); summary=x.groupby(['tf','method','scale']).agg(swings=('price','size'),mean_delay=('delay_bars','mean'),median_strength=('strength_atr','median')).reindex(pd.MultiIndex.from_product([timeframes,methods,["major","minor"]],names=["tf","method","scale"])).reset_index(); summary["swings"]=summary.swings.fillna(0).astype(int); summary["mean_delay_minutes"]=summary.mean_delay*summary.tf;
    if x.empty: raise ValueError("No swings detected in selected window") 
    if adaptive or quality: x=diagnostics(x,frames)
    if quality:
        progress("Evaluating post-confirmation outcomes")
        from phase121_quality import evaluate
        x=evaluate(x,frames)
    if structural:
        progress("Building structural diagnostics")
        from phase121_structure import enrich
        x=enrich(x,frames)
    return x,summary,frames
