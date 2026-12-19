"""Port all 40 V010 configuration identities to Double Top, with five entry modes."""
from pathlib import Path
import argparse,sys
import pandas as pd
import numpy as np
ROOT=Path(__file__).resolve().parent
sys.path[:0]=[str(ROOT.parent/'V010'),str(ROOT.parent/'V011-DT'),str(ROOT.parent/'V012-DT')]
from replay_double_top import BAR, MODES as ENTRY_MODES, read, align, tr, supertrend
from local_pattern_geometry import scan_geometry
from protection import target_floor,extends_target
from volatility_trail import volatility_multiplier,next_trailing_stop
from upgrade_qualification import structure_ok,momentum_ok
from volume_confirmation import vwap_ok,rvol_ok
from ema_confirmation import ema_ok,aligned_emas,ema_gate
from regime_filter import regime_ok, MODES
from atr_regime import atr_ratio,eligible,MODES as ATR_MODES
VARIANTS=['baseline','adaptive','watch_control','watch_protection','watch_extension','watch_both','watch_vol075','watch_vol150','watch_vol225','watch_vol_regime','watch_structure','watch_momentum','watch_qualified','watch_confirmed_only','watch_vwap','watch_rvol','watch_vwap_momentum','watch_rvol_momentum','watch_all_volume_momentum','watch_ema20','watch_ema50','watch_ema200','watch_ema_stack','watch_ema_stack_momentum']+[f'regime_{m}_{e}' for m in MODES for e in ('baseline','watch')]+[f'atr_{m}_{e}' for m in ATR_MODES for e in ('baseline','watch')]
def run(source,out,policy="strict",shortlist=True):
 d=read(source,'price_5.csv','timestamp');chart=read(source,'price15.csv','utc_close');idx=d.index;closed=idx+BAR
 if not idx.to_series().diff().dropna().eq(BAR).all():raise ValueError('5m gaps')
 if not pd.read_csv(source/'issues.csv').empty:raise ValueError('Archived Phase 1 audit not clear')
 p=pd.read_csv(source/'selected_patterns.csv');p.detected_at=pd.to_datetime(p.detected_at,utc=True);p=p[p.pattern.eq('Double Top')&p.side.eq(-1)].sort_values('detected_at')
 assert p.review_id.is_unique
 O,H,L,C=[d[k].to_numpy() for k in ('open','high','low','close')]
 atr15=tr(chart).rolling(14).mean();A=align(atr15,closed,15).to_numpy();prior_atr=tr(d).shift().rolling(14).mean().to_numpy()
 volmedian=align(atr15.rolling(96,min_periods=24).median(),closed,15).to_numpy()
 hour=chart.resample('60min',label='right',closed='right').agg(dict(open='first',high='max',low='min',close='last',volume='sum'));hour=hour[chart.close.resample('60min',label='right',closed='right').count()==4]
 inp=hour.copy();inp['timestamp']=hour.index.asi8//10**9
 q=scan_geometry(inp);q=q[q.pattern.eq('Double Top')&q.side.eq(-1)].copy()
 q['detected_at']=pd.to_datetime(q.detected_at,unit='s',utc=True);q['review_id']=range(1,len(q)+1)
 ctx={tf:read(source,f'bars__{tf}_Q143_quality.csv','timestamp') for tf in (15,60,240)}
 # Causal formation precondition: latest completed 15m Phase 1 trend BEFORE first peak.
 first_peak=pd.DatetimeIndex(pd.to_datetime(p.start,utc=True))
 previous_close=first_peak-pd.Timedelta(minutes=15)
 prior=align(ctx[15].trend,previous_close,15)
 eligibility=pd.DataFrame({'review_id':p.review_id.to_numpy(),'first_peak':first_peak,'prior_snapshot':previous_close,'prior_trend':prior.to_numpy(),'eligible':prior.eq('bullish').to_numpy()})
 out.mkdir(parents=True,exist_ok=True);eligibility.to_csv(out/'prior_context.csv',index=False)
 p=p.loc[prior.eq('bullish').to_numpy()].copy()
 print('Prior bullish Double Top candidates',len(p),'of',len(eligibility),flush=True)
 ctx1=align(ctx[60],idx,60);ctx4=align(ctx[240],idx,240)
 strict=(ctx1.trend.eq('bearish')&ctx4.trend.eq('bearish')).to_numpy() if policy=='strict' else (ctx1.trend.eq('bearish')&ctx4.trend.isin(['bearish','transitional','sideways'])&ctx4.dow.isin(['bearish','transitional','sideways'])).to_numpy()
 st=align(supertrend(chart),idx,15).eq(-1).to_numpy()
 em={n:hour.close.ewm(span=n,adjust=False,min_periods=n).mean() for n in (20,50,200)}
 hm=align(pd.DataFrame({'close':hour.close,'ema20':em[20],'close3':hour.close.shift(3),'ema50':em[50],'ema200':em[200]}),idx,60)
 structure_pass=np.array([structure_ok(-1,t,w,h) for t,w,h in zip(ctx1.trend,ctx1.dow,ctx4.trend)])
 momentum_pass=np.array([momentum_ok(-1,c,e,l) for c,e,l in zip(hm.close,hm.ema20,hm.close3)])
 session=(chart.index-pd.Timedelta(minutes=15)).floor('D');typ=(chart.high+chart.low+chart.close)/3
 vw=(typ*chart.volume).groupby(session).cumsum()/chart.volume.groupby(session).cumsum().replace(0,np.nan)
 v=align(pd.DataFrame({'close':chart.close,'vwap':vw,'session':session},index=chart.index),idx,15)
 vwap_pass=np.array([vwap_ok(-1,c,w,s==now) for c,w,s,now in zip(v.close,v.vwap,v.session,idx.floor('D'))])
 rv=align(hour.volume/hour.volume.shift().rolling(20,min_periods=20).median().replace(0,np.nan),idx,60)
 rvol_pass=np.array([rvol_ok(x) for x in rv])
 ema20_pass=np.array([ema_ok(-1,c,e) for c,e in zip(hm.close,hm.ema20)])
 ema50_pass=np.array([ema_ok(-1,c,e) for c,e in zip(hm.close,hm.ema50)])
 ema200_pass=np.array([ema_ok(-1,c,e) for c,e in zip(hm.close,hm.ema200)])
 stack_pass=np.array([aligned_emas(-1,c,x,y,z) for c,x,y,z in zip(hm.close,hm.ema20,hm.ema50,hm.ema200)])
 arrays={tf:{col:v.to_numpy() for col,v in align(ctx[tf][['major_high_price','major_low_price','minor_high_price','minor_low_price','protected_level','trend']],idx,tf).items()} for tf in (15,60)}
 # DT mirrors the Double Bottom reversal bands/lifecycle while preserving short direction.
 r15=align(atr_ratio(chart,96),idx,15).to_numpy();r60=align(atr_ratio(hour,24),idx,60).to_numpy()
 def regime_dt(mode,h,q):
  if not regime_ok('Double Top',-1,'nonconflict',h,q):return False
  if mode=='nonconflict':return True
  if h['trend']!='bearish':return False
  if mode=='direction':return True
  if any(s.get('range_state') in ('independent_range_candidate','break_pending') for s in (h,q)):return False
  return h.get('movement') in ('bearish_recovery','post_reversal_bearish_recovery','reversal_confirmed','bearish_continuation','bearish_trend')
 # Hourly watches from confirmed geometry; an upgrade requires subsequent closed-hour neckline cross.
 watch={};upgrades={};hc=hour.close.to_numpy()
 for r in q.itertuples():
  hi,lo=float(r.boundary_upper),float(r.boundary_lower)
  if not np.isfinite(hi+lo) or hi<=lo:continue
  watch.setdefault(r.detected_at,[]).append((r.review_id,hi,lo))
  i=hour.index.searchsorted(r.detected_at);end=min(i+13,len(hour))
  for k in range(max(i+1,1),end):
   if hc[k]>hi:break
   if hc[k-1]>=lo>hc[k]:
    if hour.index[k] in idx:upgrades.setdefault(hour.index[k],[]).append((lo-(hi-lo),r.review_id))
    break
 print('Hourly DT geometries',len(q),'confirmed upgrades',sum(map(len,upgrades.values())),flush=True)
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
 results=[];annual=[];ledgers=[]
 for entry_mode in (('breakdown',) if shortlist else ENTRY_MODES):
  raw=[]
  for r in p.itertuples():
   i=idx.searchsorted(r.detected_at);limit=min(idx.searchsorted(r.detected_at+pd.Timedelta(minutes=750)),len(d)-1)
   if i<1 or i>=len(d)-1:continue
   chosen=None;broken=False
   if entry_mode=='early':
    if strict[i] and C[i-1]<r.upper:chosen=i
   else:
    for k in range(i,limit):
     if C[k]>r.upper:break
     if not broken:
      if not C[k-1]>=r.lower>C[k]:continue
      if not strict[k+1]:break
      broken=True
      if entry_mode=='retest':continue
      strong=np.isfinite(prior_atr[k]) and O[k]-C[k]>=prior_atr[k]
      if entry_mode=='displacement' and not strong:break
      if entry_mode=='adaptive_entry' and not strong:continue
      chosen=k+1;break
     if not strict[k+1]:break
     if H[k]>=r.lower>C[k]:chosen=k+1;break
   if chosen is not None:raw.append((chosen,int(r.review_id),r.upper+.25*A[chosen-1]))
  signals=[x for x in raw if st[x[0]]]
  def masks(mode,j):return regime_dt(mode,ctx1.iloc[j].to_dict(),ctx4.iloc[j].to_dict())
  for variant in (('baseline','regime_nonconflict_baseline','atr_normal_baseline','atr_dual_baseline') if shortlist else VARIANTS):
   chosen=signals;engine_variant=variant
   if variant.startswith('regime_'):
    _,mode,exit=variant.split('_');chosen=[x for x in signals if masks(mode,x[0])]
    engine_variant='baseline' if exit=='baseline' else 'watch_ema_stack_momentum'
   if variant.startswith('atr_'):
    _,mode,exit=variant.split('_');chosen=[x for x in signals if masks('nonconflict',x[0]) and eligible('Double Bottom',mode,r15[x[0]],r60[x[0]])]
    engine_variant='baseline' if exit=='baseline' else 'watch_ema_stack_momentum'
   watch_mode=engine_variant.startswith('watch_')
   protection_enabled=variant in ('watch_protection','watch_both')
   extension_enabled=variant in ('watch_extension','watch_both')
   vol_settings={'watch_vol075':.75,'watch_vol150':1.5,'watch_vol225':2.25,'watch_vol_regime':'regime'}
   volatility_enabled=variant in vol_settings;volatility_setting=vol_settings.get(variant)
   qualification_mode={'watch_structure':'structure','watch_momentum':'momentum','watch_qualified':'both','watch_confirmed_only':'both','watch_vwap':'vwap','watch_rvol':'rvol','watch_vwap_momentum':'vwap_momentum','watch_rvol_momentum':'rvol_momentum','watch_all_volume_momentum':'all_volume_momentum','watch_ema20':'ema20','watch_ema50':'ema50','watch_ema200':'ema200','watch_ema_stack':'ema_stack','watch_ema_stack_momentum':'ema_stack_momentum'}.get(engine_variant,'none')
   confirmed_only=variant=='watch_confirmed_only'
   equity=10000.;last=-1;trades=[];side=-1
   for j,rid,stop in sorted(chosen):
    if j<=last:continue
    entry=O[j]*.9998;dist=stop-entry
    if not np.isfinite(dist) or dist<=0 or dist/entry>.05 or equity<=0:continue
    qty=min(equity*.01/dist,equity/entry);target=entry-2*dist;hold_end=min(j+149,len(d)-1)
    if engine_variant=='baseline':
     end=hold_end;price=C[end];reason='timeout' if end==j+149 else 'data_end'
     for k in range(j,end+1):
      if H[k]>=stop:end=k;price=max(stop,O[k]);reason='stop';break
      if L[k]<=target:end=k;price=target;reason='target';break
     extra=dict(net_per_unit=entry-price*1.0002-.0005*(entry+price*1.0002),upgrade_id=None,reason=reason,end=end,price=price)
    else:extra=callback(j,hold_end,entry,stop,target,side)
    pnl=qty*extra['net_per_unit'];equity+=pnl;last=extra['end']
    trades.append(dict(review_id=rid,entry_time=idx[j],exit_bar=idx[last],entry=entry,stop=stop,pnl=pnl,equity=equity,reason=extra['reason'],upgrade_id=extra.get('upgrade_id')))
   key=entry_mode+'__'+variant;t=pd.DataFrame(trades,columns=['review_id','entry_time','exit_bar','entry','stop','pnl','equity','reason','upgrade_id'])
   eq=np.r_[10000,t.equity.to_numpy(dtype=float)];loss=-t.loc[t.pnl<0,'pnl'].sum()
   results.append(dict(config=key,entry=entry_mode,variant=variant,patterns=len(p),raw_signals=len(raw),supertrend_signals=len(signals),qualified=len(chosen),trades=len(t),net_usdt=t.pnl.sum(),win_rate=(t.pnl>0).mean(),profit_factor=t.loc[t.pnl>0,'pnl'].sum()/loss if loss else np.nan,closed_drawdown_pct=100*max(1-eq/np.maximum.accumulate(eq)),upgrades=t.upgrade_id.notna().sum()))
   if len(t):
    t.insert(0,'config',key);ledgers.append(t)
    for year,g in t.groupby(t.entry_time.dt.year):annual.append(dict(config=key,year=year,trades=len(g),net_usdt=g.pnl.sum()))
  print('Finished',entry_mode,4 if shortlist else len(VARIANTS),'variants',flush=True)
 out.mkdir(parents=True,exist_ok=True);s=pd.DataFrame(results);s.to_csv(out/'summary.csv',index=False);pd.DataFrame(annual).to_csv(out/'annual.csv',index=False);(pd.concat(ledgers) if ledgers else pd.DataFrame(columns=['config','review_id','entry_time','exit_bar','pnl','equity'])).to_csv(out/'trades.csv',index=False)
 print(s.sort_values('net_usdt',ascending=False).head(12).to_string(index=False))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--replay',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();run(a.replay,a.out,'strict',True)
