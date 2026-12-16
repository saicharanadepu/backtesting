"""Research-only factorial experiment. Fixed-boundary proxy, not frozen strategy reproduction."""
import hashlib, json, io, zipfile, os, tempfile
from pathlib import Path
import numpy as np
import pandas as pd
from phase1_ui import structure

PATTERNS=('Bull Flag','Bear Flag','Double Top')
VERSIONS=('A_baseline','B_dow','C_smc','D_combined')
LEVELS=('plain','configured_proxy','extra')

def features(b):
    from phase2_contextual import context
    s=structure(b,2); q=context(s)
    hi=s.last_high.shift(); lo=s.last_low.shift()
    up=b.close.gt(hi)&b.close.shift().le(hi); dn=b.close.lt(lo)&b.close.shift().ge(lo)
    event=pd.Series(np.select([up,dn],[1,-1],default=0),index=b.index)
    direction=event.replace(0,np.nan).ffill().fillna(0)
    sweep=pd.Series(np.select([b.low.lt(lo)&b.close.gt(lo),b.high.gt(hi)&b.close.lt(hi)],[1,-1],default=0),index=b.index)
    return pd.DataFrame({'base':q.direction.map({'UP':1,'DOWN':-1}).fillna(0),'regime':q.regime,'dow':s.trend.map({'UP':1,'DOWN':-1}).fillna(0),'smc':direction,'bos':event.where(event.eq(direction.shift()),0),'choch':event.where(event.ne(direction.shift())&direction.shift().ne(0),0),'sweep':sweep},index=b.index)

def bars(m,tf):
    g=m.resample(f'{tf}min',closed='left',label='right'); return g.agg({'open':'first','high':'max','low':'min','close':'last','volume':'sum'}).loc[g.size().eq(tf)]

def run(data,start,end,progress=print,flow_folder=None):
    from phase2_recognition import detect
    from phase3085 import execute as double_top
    from phase303 import rsi
    start,end=pd.Timestamp(start),pd.Timestamp(end)
    m=data[['timestamp','open','high','low','close','volume']].sort_values('timestamp').copy(); m=m[m.timestamp.lt(end.timestamp()) & m.timestamp.ge(start.timestamp()-180*86400)]
    if m.empty or m.timestamp.iloc[0]>start.timestamp() or m.timestamp.iloc[-1]!=end.timestamp()-60 or not m.timestamp.diff().dropna().eq(60).all(): raise ValueError('Continuous 1-minute candles required, including selected end date')
    if not np.isfinite(m.to_numpy()).all() or (m.low<=0).any() or (m.volume<0).any() or (m.high<m[['open','close','low']].max(axis=1)).any() or (m.low>m[['open','close','high']].min(axis=1)).any(): raise ValueError('Invalid candles')
    m.index=pd.to_datetime(m.pop('timestamp'),unit='s',utc=True)
    frames={}; states={}
    cache=Path(__file__).with_name('.phase120_structure_cache'); cache.mkdir(exist_ok=True)
    source=hashlib.sha256()
    for path in sorted(Path(__file__).parent.glob('*.py')):
        source.update(path.name.encode()); source.update(path.read_bytes())
    for tf in (15,60,240,5):
        progress(f'Phase 1: {tf}M supporting structure (15M trades only)')
        btf=bars(m,tf); frames[tf]=btf
        digest=source.copy(); digest.update(str(tf).encode()); digest.update(pd.__version__.encode()); digest.update(np.__version__.encode()); digest.update(pd.util.hash_pandas_object(btf,index=True).to_numpy().tobytes())
        path=cache/(digest.hexdigest()+'.pkl')
        if path.exists():
            try:
                cached=pd.read_pickle(path)
                if cached.index.equals(btf.index):
                    states[tf]=cached; progress(f'Phase 1: {tf}M cache hit'); continue
            except (OSError,ValueError,EOFError,ImportError): pass
        states[tf]=features(btf); k=len(btf)//2
        if k>30:
            progress(f'Phase 1: {tf}M causal prefix validation')
            pd.testing.assert_frame_equal(states[tf].iloc[:k],features(btf.iloc[:k]),check_dtype=False)
        fd,tmp=tempfile.mkstemp(dir=cache,suffix='.tmp'); os.close(fd)
        try:
            states[tf].to_pickle(tmp); os.replace(tmp,path)
        finally:
            if os.path.exists(tmp): os.unlink(tmp)
        progress(f'Phase 1: {tf}M checkpoint saved')
    b=frames[15]; f=states[15].copy()
    for tf in (5,60,240): f=f.join(states[tf].add_suffix(f'_{tf}').reindex(b.index,method='ffill'))
    f['rsi']=rsi(b.close); f['rvol']=b.volume/b.volume.shift().rolling(20).mean(); f['momentum']=b.close.diff(5); f['delta']=np.nan
    audit=pd.DataFrame()
    if flow_folder:
        from phase3067 import aggregate_two_threads as aggregate
        o,audit=aggregate(flow_folder,start,end,lambda n,t:progress(f'Order flow {n}/{t}'),allow_partial=True)
        bad_days=audit.loc[audit.id_gaps.gt(0),'day']
        audit.loc[audit.id_gaps.gt(0),'status']='id_gaps'
        o=o.loc[~o.index.strftime('%Y-%m-%d').isin(bad_days)]
        o.index+=pd.Timedelta(minutes=15); o=o.reindex(b.index); valid=(o.volume-b.volume).abs().div(b.volume.replace(0,np.nan)).le(.01)&(o.high-b.high).abs().le(.11)&(o.low-b.low).abs().le(.11)
        f['delta']=((o.buy-o.sell)/o.volume.replace(0,np.nan)).where(valid)
    atr=pd.concat([b.high-b.low,(b.high-b.close.shift()).abs(),(b.low-b.close.shift()).abs()],axis=1).max(axis=1).rolling(14).mean()
    candidates=[]
    for side,name in [(1,'Bull Flag'),(-1,'Bear Flag')]:
        progress('Phase 2: '+name); x=b if side==1 else pd.DataFrame(dict(open=-b.open,high=-b.low,low=-b.high,close=-b.close),index=b.index)
        for r in detect(x).itertuples():
            upper,lower=(r.upper_end,r.lower_end) if side==1 else (-r.lower_end,-r.upper_end)
            i=b.index.searchsorted(r.detected_at)
            for k in range(i+1,min(i+51,len(b))):
                c=b.iloc[k]
                if (side==1 and c.close<lower) or (side==-1 and c.close>upper): break
                if side*(c.close-(upper if side==1 else lower))>0:
                    candidates.append((name,side,b.index[k],lower-.5*atr.iloc[k] if side==1 else upper+.5*atr.iloc[k],str(r.detected_at))); break
    progress('Phase 2: Double Top original recognition')
    rec=double_top(data,start,end,lambda n,t,label:progress(f'{label} {n}/{t}'))
    for r in rec['patterns'].itertuples():
        if r.significance!='rejected' and pd.notna(r.retest_at) and (pd.isna(r.failure_at) or r.failure_at>r.retest_at): candidates.append(('Double Top',-1,pd.Timestamp(r.retest_at),r.upper+.25*r.atr,str(r.review_id)))
    # Common fixed-risk execution, conservative stop-first on ambiguous minutes.
    raw=[]; mi=m.index; arr=m[['open','high','low','close']].to_numpy(); fee=.0005; slip=.0002
    for name,side,t,stop,id in sorted(candidates,key=lambda x:x[2]):
        if not start<=t<end or t not in f.index or not np.isfinite(stop): continue
        j=mi.searchsorted(t); entry=arr[j,0]*(1+side*slip); dist=side*(entry-stop)
        if dist<=0 or dist/entry>.05: continue
        target=entry+side*2*dist
        if target<=0: continue
        last=min(j+750,len(m)); reason='timeout'; price=arr[last-1,3]; k=last-1
        for k in range(j,last):
            op,h,l,c=arr[k]; hit=l<=stop if side==1 else h>=stop; tp=h>=target if side==1 else l<=target
            if hit: price=min(op,stop) if side==1 else max(op,stop); reason='stop'; break
            if tp: price=target; reason='target'; break
        exitp=price*(1-side*slip); net=(side*(exitp-entry)-fee*(entry+exitp))/dist
        raw.append(dict(pattern=name,side=side,entry_time=t,exit_time=mi[k],candidate_id=name+'|'+id+'|'+str(t)+'|'+str(stop),entry=entry,stop=stop,target=target,net_r=net,reason=reason))
    cols=['pattern','side','entry_time','exit_time','candidate_id','entry','stop','target','net_r','reason']; raw=pd.DataFrame(raw,columns=cols).drop_duplicates(['pattern','entry_time','stop']); rows=[]; ledgers=[]; decisions=[]; years=[]
    def metrics(g):
        r=g.net_r.to_numpy(dtype=float); eq=np.r_[0,r.cumsum()]; loss=-r[r<0].sum(); return dict(trades=len(r),wins=int((r>0).sum()),losses=int((r<0).sum()),win_rate=100*(r>0).mean() if len(r) else np.nan,net_r=r.sum(),net_pnl_fixed_100_risk=100*r.sum(),profit_factor=r[r>0].sum()/loss if loss else np.nan,drawdown_r=float((np.maximum.accumulate(eq)-eq).max()))
    for name in PATTERNS:
        pool=raw[raw.pattern.eq(name)]; baseline={}
        for version in VERSIONS:
            for level in LEVELS:
                key=f'{name}|{version}|{level}'; progress('Phase 3: '+key); selected=[]; last=None
                for r in pool.itertuples(index=False):
                    a=f.loc[r.entry_time]; sd=r.side
                    # Continuations require major or local support; reversals permit local shift against major trend.
                    base=(a.base_240==sd or a.base_60==sd) if name!='Double Top' else (a.base==sd or a.base_60==sd or a.regime in ('TRANSITION','REVERSAL'))
                    dow=sum(a[c]==sd for c in ('dow','dow_60','dow_240'))>=2
                    smc=(a.smc==sd or a.smc_5==sd) and a.smc_60!=-sd
                    ok=base and (dow if version in ('B_dow','D_combined') else True) and (smc if version in ('C_smc','D_combined') else True)
                    why='context_reject' if not ok else 'accepted'
                    if ok and level!='plain':
                        ok=bool(sd*a.momentum>0 and sd*(a.rsi-50)>0); why='configured_proxy_reject' if not ok else why
                    if ok and level=='extra':
                        ok=bool(a.rvol>=1.2 and a.smc_5==sd and (not flow_folder or sd*a.delta>0)); why=('order_flow_unverified' if flow_folder and pd.isna(a.delta) else 'extra_reject') if not ok else why
                    if ok and last is not None and r.entry_time<=last: ok=False; why='overlap'
                    decisions.append(dict(config=key,candidate_id=r.candidate_id,accepted=ok,reason=why,net_r_counterfactual=r.net_r))
                    if ok: selected.append(r._asdict()); last=r.exit_time
                g=pd.DataFrame(selected,columns=cols); ids=set(g.candidate_id)
                if version=='A_baseline': baseline[level]=g
                ref=baseline[level]; missed=ref[~ref.candidate_id.isin(ids)]
                rows.append(dict(config=key,pattern=name,version=version,level=level,**metrics(g),avoided_losses=int((missed.net_r<0).sum()),missed_winners=int((missed.net_r>0).sum())))
                ledgers.append(g.assign(config=key))
                for year in range(start.year,(end-pd.Timedelta(seconds=1)).year+1):
                    subset=g[g.entry_time.map(lambda t:t.year).eq(year)]; years.append(dict(config=key,year=year,**metrics(subset)))
    return {'order_flow_audit':audit,'summary':pd.DataFrame(rows),'trades':pd.concat(ledgers,ignore_index=True),'decisions':pd.DataFrame(decisions,columns=['config','candidate_id','accepted','reason','net_r_counterfactual']),'yearly':pd.DataFrame(years),'market_context':f.reset_index(names='closed_at'),'candidates':raw}

def package(result):
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for name,frame in result.items():
            with z.open(name+'.csv','w',force_zip64=True) as raw:
                with io.TextIOWrapper(raw,encoding='utf-8',newline='') as text:
                    frame.to_csv(text,index=False,chunksize=10000)
        z.writestr('metadata.json',json.dumps({'phase':'1.20 experimental proxy','frozen_execution_reproduced':False,'risk_dollars_per_trade':100,'fee_bps':5,'slippage_bps':2,'independent_accuracy':None,'production':False}))
    return out.getvalue()
