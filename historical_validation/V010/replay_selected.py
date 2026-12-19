import sys, pathlib, pandas as pd,numpy as np
from types import ModuleType
from protection import target_floor, extends_target
from volatility_trail import volatility_multiplier, next_trailing_stop
from upgrade_qualification import structure_ok, momentum_ok, qualifies
from volume_confirmation import vwap_ok,rvol_ok,volume_gate
from ema_confirmation import ema_ok,aligned_emas,ema_gate
from regime_filter import regime_ok, MODES
from atr_regime import atr_ratio, eligible, parent_variant, MODES as ATR_MODES
import argparse, zipfile, tempfile
parser=argparse.ArgumentParser(); parser.add_argument('--engine',required=True); parser.add_argument('--replay',required=True); parser.add_argument('--out',default='adaptive_results'); parser.add_argument('--shortlist',action='store_true'); opt=parser.parse_args()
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
# 15m ATR14 simple mean, consistent with candidate engine; rolling median uses only closed 15m candles.
atr15=pd.concat([chart.high-chart.low,(chart.high-chart.close.shift()).abs(),(chart.low-chart.close.shift()).abs()],axis=1).max(axis=1).rolling(14).mean()
atr15_median=atr15.rolling(96,min_periods=24).median()
# V006 qualification sources: only 1h/4h snapshots closed by the 5m bar open.
context60=cr._frame(p,'bars__60_Q143_quality.csv','timestamp',['timestamp','trend','dow'])
context240=states[240].trend
hour_momentum=pd.DataFrame({'close':hour.close,'ema20':hour.close.ewm(span=20,adjust=False,min_periods=20).mean(),'close3':hour.close.shift(3)})
# V007: UTC session VWAP proxy from complete 15m OHLCV candles, assigned by
# opening timestamp; RVOL compares a completed 1h volume to prior 20 hours.
session15=(chart.index-pd.Timedelta(minutes=15)).floor('D')
typical15=(chart.high+chart.low+chart.close)/3
vwap15=(typical15*chart.volume).groupby(session15).cumsum()/chart.volume.groupby(session15).cumsum().replace(0,np.nan)
vwap_context=pd.DataFrame({'close':chart.close,'vwap':vwap15,'session':session15},index=chart.index)
rvol60=hour.volume/hour.volume.shift(1).rolling(20,min_periods=20).median().replace(0,np.nan)
# V008: EMA values computed on completed hourly closes, with full warm-up.
ema_context=pd.DataFrame({'close':hour.close,**{f'ema{n}':hour.close.ewm(span=n,adjust=False,min_periods=n).mean() for n in (20,50,200)}})
regime_frames={tf:cr._frame(p,f'bars__{tf}_Q143_quality.csv','timestamp',['timestamp','trend','dow','movement','range_state','conflict172']) for tf in (60,240)}
atr_ratios={15:atr_ratio(chart,96),60:atr_ratio(hour,24)}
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
 # Gate signals at detection, before simulated 5m execution. No future snapshots.
 stamps=pd.DatetimeIndex(s.detected_at)
 snapshots={tf:regime_frames[tf].reindex(stamps,method='ffill',tolerance=pd.Timedelta(minutes=tf-1)).to_dict('records') for tf in (60,240)}
 masks={mode:np.array([regime_ok(pattern,side,mode,h,q) for h,q in zip(snapshots[60],snapshots[240])],dtype=bool) for mode in MODES}
 decision=s[['review_id','detected_at']].copy()
 for tf in (60,240):
  for c in regime_frames[tf].columns: decision[f'{tf}_{c}']=[v[c] for v in snapshots[tf]]
 for mode in MODES: decision[mode]=masks[mode]
 decision.to_csv(out/f'{cid}_regime_decisions.csv',index=False)
 # V010 ATR selection uses completed 15m/1h bars and prior 24h medians.
 ar={tf:atr_ratios[tf].reindex(stamps,method='ffill',tolerance=pd.Timedelta(minutes=tf-1)).to_numpy() for tf in (15,60)}
 atr_masks={m:np.array([eligible(pattern,m,x,y) for x,y in zip(ar[15],ar[60])],dtype=bool) for m in ATR_MODES}
 decision=s[['review_id','detected_at']].copy()
 decision['atr_ratio15']=ar[15];decision['atr_ratio60']=ar[60];decision['prior_regime']=masks['nonconflict'] if cid!='BEF-L01' else True
 for m in ATR_MODES: decision[m]=atr_masks[m]
 decision.to_csv(out/f'{cid}_atr_decisions.csv',index=False)
 trail=e.MODEL['trail'] if e is cr.bottom else e.TRAIL
 cb=e.exit_callback(e.MODEL,d,chart,states,s) if e is cr.bottom else None
 args=(d,s,side,'early',2,.25,.0005,.0002,.01,10000)
 t,_=cr.simulate(*args,bar_minutes=5,trail_steps=trail,exit_rule=cb)
 O,H,L,C,A=[d[k].to_numpy() for k in ['open','high','low','close','atr']]; idx=d.index; rev=(chart.close<chart.low.shift()).reindex(idx+pd.Timedelta(minutes=5),fill_value=False).to_numpy()
 # Closed-bar structure exported by the existing swing engine.
 levels={tf:cr._frame(p,f'bars__{tf}_Q143_quality.csv','timestamp',['timestamp','major_high_price','major_low_price','minor_high_price','minor_low_price','protected_level','trend']).reindex(idx,method='ffill') for tf in (15,60)}
 arrays={tf:{c:v[c].to_numpy() for c in v} for tf,v in levels.items()}
 volmedian=atr15_median.reindex(idx+pd.Timedelta(minutes=5),method='ffill').to_numpy()
 context1=context60.reindex(idx,method='ffill',tolerance=pd.Timedelta(minutes=59))
 context4=context240.reindex(idx,method='ffill',tolerance=pd.Timedelta(minutes=239))
 momentum1=hour_momentum.reindex(idx,method='ffill',tolerance=pd.Timedelta(minutes=59))
 structure_pass=np.array([structure_ok(side,t,d,h) for t,d,h in zip(context1.trend,context1.dow,context4)],dtype=bool)
 momentum_pass=np.array([momentum_ok(side,c,e,l) for c,e,l in zip(momentum1.close,momentum1.ema20,momentum1.close3)],dtype=bool)
 vwap1=vwap_context.reindex(idx,method='ffill',tolerance=pd.Timedelta(minutes=14))
 rv1=rvol60.reindex(idx,method='ffill',tolerance=pd.Timedelta(minutes=59))
 vwap_pass=np.array([vwap_ok(side,c,v,s==now) for c,v,s,now in zip(vwap1.close,vwap1.vwap,vwap1.session,idx.floor('D'))],dtype=bool)
 rvol_pass=np.array([rvol_ok(v) for v in rv1],dtype=bool)
 ema1=ema_context.reindex(idx,method='ffill',tolerance=pd.Timedelta(minutes=59))
 ema20_pass=np.array([ema_ok(side,c,e) for c,e in zip(ema1.close,ema1.ema20)],dtype=bool)
 ema50_pass=np.array([ema_ok(side,c,e) for c,e in zip(ema1.close,ema1.ema50)],dtype=bool)
 ema200_pass=np.array([ema_ok(side,c,e) for c,e in zip(ema1.close,ema1.ema200)],dtype=bool)
 stack_pass=np.array([aligned_emas(side,c,e20,e50,e200) for c,e20,e50,e200 in zip(ema1.close,ema1.ema20,ema1.ema50,ema1.ema200)],dtype=bool)
 watch={}
 for r in hrows.itertuples(): watch.setdefault(r.detected_at,[]).append((r.review_id,r.upper,r.lower))
 def callback(j,hold_end,entry,stop,target,side):
  active=stop; up=None; pending=None; watched=False; mode='normal'; best=0.; dist=abs(entry-stop); protection_armed=False; protection_floor=None; initial_touched=False; vol_armed=False; vol_best_close=None; vol_updates=0; vol_last_multiplier=None; blocked_watch=0; blocked_upgrade=0; blocked_target_hold=0; allowed_watch=0; allowed_upgrade=0
  def gate(k): return ema_gate(qualification_mode,structure_pass[k],momentum_pass[k],vwap_pass[k],rvol_pass[k],ema20_pass[k],ema50_pass[k],ema200_pass[k],stack_pass[k])
  def structural_target(k,tf,price):
   a=arrays[tf]; keys=['minor_high_price','major_high_price'] if side==1 else ['minor_low_price','major_low_price']
   candidates=[float(a[x][k]) for x in keys if np.isfinite(a[x][k]) and side*(a[x][k]-price)>0]
   return min(candidates,key=lambda x:side*(x-price)) if candidates else None
  target=structural_target(j,15,entry) or target
  initial=target; reason='data_end'; price=C[-1]; k=j
  while k<len(d):
   stamp=idx[k]
   if watch_mode and mode!='upgraded':
    for rid,hi,lo in watch.get(stamp,[]):
     if confirmed_only or not gate(k):
      blocked_watch+=1; continue
     pending=(rid,hi,lo); watched=True; allowed_watch+=1
    if pending and side*(O[k]-(pending[2] if side==1 else pending[1]))<=0: pending=None
    for new,rid in upgrades.get(stamp,[]):
     if side*(new-O[k])>0:
      if not gate(k): blocked_upgrade+=1; continue
      candidate=structural_target(k,60,O[k]) or new
      if extension_enabled and not extends_target(candidate,target,side): continue
      target=candidate; up=rid; mode='upgraded'; pending=None; allowed_upgrade+=1; break
   if (L[k]<=active if side==1 else H[k]>=active):
    price=min(active,O[k]) if side==1 else max(active,O[k]); reason='trail_stop' if active!=stop else 'stop'; break
   hit=H[k]>=target if side==1 else L[k]<=target
   if hit and mode=='normal' and pending is not None and watch_mode:
    if gate(k): mode='watch'
    else: blocked_target_hold+=1; price=target; reason='target'; break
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
   # V005: once the initial structural target is touched while holding, trail
   # favorable CLOSED prices using closed 15m ATR; update only for the next bar.
   if volatility_enabled and mode in ('watch','upgraded'):
    if not vol_armed and (H[k]>=initial if side==1 else L[k]<=initial):
     vol_armed=True; initial_touched=True; vol_best_close=C[k]
    if vol_armed:
     if side*(C[k]-vol_best_close)>0: vol_best_close=C[k]
     mult=volatility_multiplier(A[k],volmedian[k]) if volatility_setting=='regime' else float(volatility_setting)
     vol_last_multiplier=mult
     proposed=next_trailing_stop(active,vol_best_close,C[k],A[k],side,mult)
     if proposed!=active:
      active=proposed; vol_updates+=1
      protection_floor=proposed; protection_armed=True
   tf=60 if mode=='upgraded' else 15
   if k+1<len(d):
    a=arrays[tf]; protected=a['protected_level'][k+1]; atr=A[k]
    if np.isfinite(protected) and np.isfinite(atr):
     proposed=protected-side*.25*atr
     if side*(proposed-active)>0 and side*(C[k]-proposed)>0: active=proposed
   if k==len(d)-1: price=C[k];break
   k+=1
  ep=price*(1-side*.0002)
  return dict(price=price,reason=reason,end=k,net_per_unit=side*(ep-entry)-.0005*(entry+ep),upgrade_id=up,watched=watched,initial_target=initial,final_target=target,initial_target_touched=initial_touched,protection_armed=protection_armed,protection_floor=protection_floor,volatility_armed=vol_armed,volatility_updates=vol_updates,volatility_last_multiplier=vol_last_multiplier,blocked_watch=blocked_watch,blocked_upgrade=blocked_upgrade,blocked_target_hold=blocked_target_hold,allowed_watch=allowed_watch,allowed_upgrade=allowed_upgrade)
 out=pathlib.Path(opt.out);out.mkdir(parents=True,exist_ok=True)
 for variant in ['baseline','adaptive','watch_control','watch_protection','watch_extension','watch_both','watch_vol075','watch_vol150','watch_vol225','watch_vol_regime','watch_structure','watch_momentum','watch_qualified','watch_confirmed_only','watch_vwap','watch_rvol','watch_vwap_momentum','watch_rvol_momentum','watch_all_volume_momentum','watch_ema20','watch_ema50','watch_ema200','watch_ema_stack','watch_ema_stack_momentum']+[f'regime_{mode}_{exit}' for mode in MODES for exit in ('baseline','watch')]+[f'atr_{mode}_{exit}' for mode in ATR_MODES for exit in ('baseline','watch')]:
  if opt.shortlist and variant!={'BF-L01':'regime_nonconflict_watch','BEF-L01':'baseline','DB-L01':'regime_nonconflict_baseline'}[cid]:continue
  is_regime=variant.startswith('regime_')
  mode=variant.split('_')[1] if is_regime else None
  engine_variant=('baseline' if variant.endswith('_baseline') else ('watch_momentum' if cid=='BF-L01' else 'watch_ema_stack_momentum')) if is_regime else variant
  chosen=s.loc[masks[mode]].copy() if is_regime else s
  if variant.startswith('atr_'):
   _,mode,exit=variant.split('_')
   parent=parent_variant(cid,exit)
   engine_variant=('baseline' if exit=='baseline' else ('watch_momentum' if cid=='BF-L01' else 'watch_ema_stack_momentum'))
   parent_mask=masks['nonconflict'] if parent.startswith('regime_') else np.ones(len(s),dtype=bool)
   chosen=s.loc[parent_mask & atr_masks[mode]].copy()
  variant_args=(d,chosen,*args[2:])
  watch_mode=engine_variant.startswith('watch_')
  protection_enabled=variant in ('watch_protection','watch_both')
  extension_enabled=variant in ('watch_extension','watch_both')
  vol_settings={'watch_vol075':.75,'watch_vol150':1.5,'watch_vol225':2.25,'watch_vol_regime':'regime'}
  volatility_enabled=variant in vol_settings
  volatility_setting=vol_settings.get(variant)
  qualification_mode={'watch_structure':'structure','watch_momentum':'momentum','watch_qualified':'both','watch_confirmed_only':'both','watch_vwap':'vwap','watch_rvol':'rvol','watch_vwap_momentum':'vwap_momentum','watch_rvol_momentum':'rvol_momentum','watch_all_volume_momentum':'all_volume_momentum','watch_ema20':'ema20','watch_ema50':'ema50','watch_ema200':'ema200','watch_ema_stack':'ema_stack','watch_ema_stack_momentum':'ema_stack_momentum'}.get(engine_variant,'none')
  confirmed_only=variant=='watch_confirmed_only'
  u=t if variant=='baseline' else cr.simulate(*variant_args,bar_minutes=5,trail_steps=trail,exit_rule=(cb if engine_variant=='baseline' else callback))[0]
  u.to_csv(out/f'{cid}_{variant}.csv',index=False)
  eq=np.r_[10000,u.equity.to_numpy()]; loss=-u.loc[u.pnl<0,'pnl'].sum(); gain=u.loc[u.pnl>0,'pnl'].sum()
  results.append(dict(candidate=cid,variant=variant,signals_before=before,signals_filtered=len(rejected)+(len(s)-len(chosen)),trades=len(u),profit=u.pnl.sum(),win_rate=(u.pnl>0).mean(),profit_factor=gain/loss if loss else np.nan,drawdown_pct=100*max(1-eq/np.maximum.accumulate(eq)),upgrades=u.upgrade_id.notna().sum() if 'upgrade_id' in u else 0,protected_trades=int(u.protection_armed.sum()) if 'protection_armed' in u else 0,volatility_armed_trades=int(u.volatility_armed.sum()) if 'volatility_armed' in u else 0,volatility_updates=int(u.volatility_updates.sum()) if 'volatility_updates' in u else 0,blocked_watch=int(u.blocked_watch.sum()) if 'blocked_watch' in u else 0,blocked_upgrade=int(u.blocked_upgrade.sum()) if 'blocked_upgrade' in u else 0,blocked_target_hold=int(u.blocked_target_hold.sum()) if 'blocked_target_hold' in u else 0,allowed_watch=int(u.allowed_watch.sum()) if 'allowed_watch' in u else 0,allowed_upgrade=int(u.allowed_upgrade.sum()) if 'allowed_upgrade' in u else 0))
  print(results[-1],flush=True)
pd.DataFrame(results).to_csv(pathlib.Path(opt.out)/'summary.csv',index=False)

