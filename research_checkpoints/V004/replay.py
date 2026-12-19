import sys, pathlib, pandas as pd,numpy as np
from types import ModuleType
from protection import target_floor, extends_target
import argparse, zipfile, tempfile
parser=argparse.ArgumentParser(); parser.add_argument('--engine',required=True); parser.add_argument('--replay',required=True); parser.add_argument('--out',default='adaptive_results'); opt=parser.parse_args()
work=tempfile.TemporaryDirectory(); root=pathlib.Path(work.name)
with zipfile.ZipFile(opt.engine) as z: z.extractall(root/'engine')
with zipfile.ZipFile(opt.replay) as z: z.extractall(root/'replay')
R=root/'engine/app/locked_engine';sys.path[:0]=[str(R),str(R/'phase2')]
import candidate_registry as cr
from local_pattern_geometry import scan_geometry
p=root/'replay'; cr.verify(); five=cr._frame(p,'price_5.csv','timestamp'); chart=cr._frame(p,'price15.csv','utc_close'); end=five.index[-1]+pd.Timedelta(minutes=5)
states={tf:cr._frame(p,f'bars__{tf}_Q143_quality.csv','timestamp',['timestamp','trend','consensus176']) for tf in (15,60,240)}
base=pd.read_csv(p/'selected_patterns.csv'); cols=['detected_at','start','end'];
for c in cols:base[c]=pd.to_datetime(base[c],utc=True)
hour=chart.resample('60min',label='right',closed='right').agg(dict(open='first',high='max',low='min',close='last',volume='sum')); hour=hour[chart.close.resample('60min',label='right',closed='right').count()==4]; inp=hour.copy();inp['timestamp']=hour.index.asi8//10**9
q=scan_geometry(inp); q=q[q.pattern.isin(cr.ACTIVE)].copy();q=q.rename(columns={'boundary_upper':'upper','boundary_lower':'lower'}); 
for c in cols:q[c]=pd.to_datetime(q[c],unit='s',utc=True)
q['review_id']=np.arange(len(q))+1; q['context_status']='experimental';q['context_direction']='experimental';q['context_regime']='experimental'; print('hour patterns',q.pattern.value_counts().to_dict(),flush=True)
fif=chart.copy();fif.index-=pd.Timedelta(minutes=15);fif=fif.loc[fif.index>=five.index[0]]
def supertrend(frame, n=10, multiplier=3):
 h,l,c=(frame[x].to_numpy(dtype=float) for x in ['high','low','close'])
 prev=np.r_[np.nan,c[:-1]]; tr=np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev))); tr[0]=h[0]-l[0]
 atr=np.full(len(c),np.nan); direction=np.zeros(len(c),dtype=int)
 atr[n-1]=tr[:n].mean(); upper=lower=np.nan
 for i in range(n-1,len(c)):
  if i>=n: atr[i]=(atr[i-1]*(n-1)+tr[i])/n
  u=(h[i]+l[i])/2+multiplier*atr[i]; b=(h[i]+l[i])/2-multiplier*atr[i]
  if i==n-1: upper,lower=u,b; direction[i]=-1; continue
  upper=u if u<upper or c[i-1]>upper else upper
  lower=b if b>lower or c[i-1]<lower else lower
  direction[i]= (1 if c[i]>upper else -1) if direction[i-1]==-1 else (-1 if c[i]<lower else 1)
 return pd.Series(direction,index=frame.index)
st=supertrend(chart)
results=[]
for pattern,(cid,name,side,e) in cr.ACTIVE.items():
 def signals(engine,ex,ch,rows,st,minutes):
  engine.BAR=pd.Timedelta(minutes=minutes)
  if engine is cr.bottom:
   d,r,a,b,c,v,w,z=engine.prepare(ex,ch,st,rows); s,_=engine.signals_for(engine.MODEL,d,r,a,b,c,v,w,z,end)
  else:
   d,a,v,w,z=engine.prepare(ex,ch,{tf:st[tf].trend for tf in (60,240)});s,_=engine.signals_for(engine.MODEL,d,ch,rows,a,v,w,z,end)
  return d,s
 hrows=q[q.pattern==pattern].copy(); _,hs=signals(e,fif,hour,hrows,{15:states[60],60:states[60],240:states[240]},15)
 # measured move from original 1H formation envelope, not risk multiple
 hmap={r.review_id:(r.upper,r.lower) for r in hrows.itertuples()}; upgrades={}
 for r in hs.itertuples():
  hi,lo=hmap[r.review_id]; target=hi+(hi-lo) if side==1 else lo-(hi-lo); upgrades.setdefault(r.detected_at,[]).append((target,r.review_id))
 d,s=signals(e,five,chart,base[base.pattern==pattern].copy(),states,5)
 before=len(s)
 s=s.copy(); s['supertrend_direction']=st.reindex(pd.DatetimeIndex(s.detected_at),method='ffill').to_numpy()
 rejected=s[s.supertrend_direction!=side]; out=pathlib.Path(opt.out);out.mkdir(parents=True,exist_ok=True);rejected.to_csv(out/f'{cid}_filtered.csv',index=False)
 s=s[s.supertrend_direction==side].copy()
 trail=e.MODEL['trail'] if e is cr.bottom else e.TRAIL
 cb=e.exit_callback(e.MODEL,d,chart,states,s) if e is cr.bottom else None
 args=(d,s,side,'early',2,.25,.0005,.0002,.01,10000)
 t,_=cr.simulate(*args,bar_minutes=5,trail_steps=trail,exit_rule=cb)
 O,H,L,C,A=[d[k].to_numpy() for k in ['open','high','low','close','atr']]; idx=d.index; rev=(chart.close<chart.low.shift()).reindex(idx+pd.Timedelta(minutes=5),fill_value=False).to_numpy()
 # Closed-bar structure exported by the existing swing engine.
 levels={tf:cr._frame(p,f'bars__{tf}_Q143_quality.csv','timestamp',['timestamp','major_high_price','major_low_price','minor_high_price','minor_low_price','protected_level','trend']).reindex(idx,method='ffill') for tf in (15,60)}
 arrays={tf:{c:v[c].to_numpy() for c in v} for tf,v in levels.items()}
 watch={}
 for r in hrows.itertuples(): watch.setdefault(r.detected_at,[]).append((r.review_id,r.upper,r.lower))
 def callback(j,hold_end,entry,stop,target,side):
  active=stop; up=None; pending=None; watched=False; mode='normal'; best=0.; dist=abs(entry-stop); protection_armed=False; protection_floor=None; initial_touched=False
  def structural_target(k,tf,price):
   a=arrays[tf]; keys=['minor_high_price','major_high_price'] if side==1 else ['minor_low_price','major_low_price']
   candidates=[float(a[x][k]) for x in keys if np.isfinite(a[x][k]) and side*(a[x][k]-price)>0]
   return min(candidates,key=lambda x:side*(x-price)) if candidates else None
  target=structural_target(j,15,entry) or target
  initial=target; reason='data_end'; price=C[-1]; k=j
  while k<len(d):
   stamp=idx[k]
   if watch_mode and mode!='upgraded':
    for rid,hi,lo in watch.get(stamp,[]): pending=(rid,hi,lo); watched=True
    if pending and side*(O[k]-(pending[2] if side==1 else pending[1]))<=0: pending=None
    for new,rid in upgrades.get(stamp,[]):
     if side*(new-O[k])>0:
      candidate=structural_target(k,60,O[k]) or new
      if extension_enabled and not extends_target(candidate,target,side): continue
      target=candidate; up=rid; mode='upgraded'; pending=None; break
   if (L[k]<=active if side==1 else H[k]>=active):
    price=min(active,O[k]) if side==1 else max(active,O[k]); reason='trail_stop' if active!=stop else 'stop'; break
   hit=H[k]>=target if side==1 else L[k]<=target
   if hit and mode=='normal' and pending is not None and watch_mode: mode='watch'
   elif hit and mode!='watch': price=target; reason='target'; break
   if mode=='watch' and pending is None: price=O[k]; reason='watch_invalidated'; break
   if pending and side*(C[k]-(pending[2] if side==1 else pending[1]))<=0:
    pending=None
    if mode=='watch' and k+1<len(d): k+=1;price=O[k];reason='watch_invalidated';break
   # V003: only watch/upgrade positions that continue past their original target.
   # Observe the completed 5m candle; protective order is effective next bar.
   if protection_enabled and mode in ('watch','upgraded') and not initial_touched and (H[k]>=initial if side==1 else L[k]<=initial):
    initial_touched=True
    proposed=target_floor(initial,A[k],side)
    if proposed is not None and side*(proposed-active)>0:
     protection_floor=proposed; protection_armed=True
     if side*(C[k]-proposed)<=0:
      if k+1<len(d):
       k+=1; price=O[k]; reason='target_protection_next_open'; break
     else: active=proposed
   tf=60 if mode=='upgraded' else 15
   if k+1<len(d):
    a=arrays[tf]; protected=a['protected_level'][k+1]; atr=A[k]
    if np.isfinite(protected) and np.isfinite(atr):
     proposed=protected-side*.25*atr
     if side*(proposed-active)>0 and side*(C[k]-proposed)>0: active=proposed
   if k==len(d)-1: price=C[k];break
   k+=1
  ep=price*(1-side*.0002)
  return dict(price=price,reason=reason,end=k,net_per_unit=side*(ep-entry)-.0005*(entry+ep),upgrade_id=up,watched=watched,initial_target=initial,final_target=target,initial_target_touched=initial_touched,protection_armed=protection_armed,protection_floor=protection_floor)
 out=pathlib.Path(opt.out);out.mkdir(parents=True,exist_ok=True)
 for variant in ['baseline','adaptive','watch_control','watch_protection','watch_extension','watch_both']:
  watch_mode=variant.startswith('watch_')
  protection_enabled=variant in ('watch_protection','watch_both')
  extension_enabled=variant in ('watch_extension','watch_both')
  u=t if variant=='baseline' else cr.simulate(*args,bar_minutes=5,trail_steps=trail,exit_rule=callback)[0]
  u.to_csv(out/f'{cid}_{variant}.csv',index=False)
  eq=np.r_[10000,u.equity.to_numpy()]; loss=-u.loc[u.pnl<0,'pnl'].sum(); gain=u.loc[u.pnl>0,'pnl'].sum()
  results.append(dict(candidate=cid,variant=variant,signals_before=before,signals_filtered=len(rejected),trades=len(u),profit=u.pnl.sum(),win_rate=(u.pnl>0).mean(),profit_factor=gain/loss if loss else np.nan,drawdown_pct=100*max(1-eq/np.maximum.accumulate(eq)),upgrades=u.upgrade_id.notna().sum() if 'upgrade_id' in u else 0,protected_trades=int(u.protection_armed.sum()) if 'protection_armed' in u else 0))
  print(results[-1],flush=True)
pd.DataFrame(results).to_csv(pathlib.Path(opt.out)/'summary.csv',index=False)
