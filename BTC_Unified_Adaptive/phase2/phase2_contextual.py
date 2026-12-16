"""Exploratory contextual PA replay; existing detectors, frozen V1.13 direction."""
import numpy as np
import pandas as pd
from phase1_v113 import states
from phase1_hierarchy import compute
from phase1_market import classify
from local_pattern_geometry import scan_geometry
from local_price_action import SCENARIOS
from trade_execution_policy import enforce

CONT=set(['Bull Flag Continuation','Bear Flag Continuation','Bullish Pennant','Bearish Pennant','Cup and Handle','Inverse Cup and Handle','Ascending Channel','Descending Channel'])
REV=set(['Double Bottom','Double Top','Triple Bottom','Triple Top','Inverse Head and Shoulders','Head and Shoulders','Falling Wedge','Rising Wedge','Rounded Bottom','Rounded Top','Diamond Bottom','Diamond Top'])
TRAP=set(['Bull Trap','Bear Trap','Consolidation Fakeout'])
RANGE=set(['Rejection Without Sweep','Equal Lows','Equal Highs','Horizontal Channel'])
FLIP=set(['Support to Resistance Flip','Resistance to Support Flip'])
CATALOG={p:('continuation' if p in CONT else 'reversal' if p in REV else 'fakeout' if p in TRAP else 'range_rejection' if p in RANGE else 'flip' if p in FLIP else 'phase3_deferred' if p=='Liquidity Sweep Reversal' else 'breakout') for p in SCENARIOS}

def context(f):
    hierarchy=compute(f); v=states(f,hierarchy); q=hierarchy[2]; m=classify(f,q)
    d=v.external_direction; prior=d.shift(); changed=d.ne(prior)&d.isin(['UP','DOWN'])&prior.isin(['UP','DOWN'])
    rev=changed & v.break_event.eq('PROTECTED_BREAK') & m.body_atr.ge(1)
    # Reversal window expires after three closed direction bars; any opposite change cancels it.
    recent=d.where(rev, 'NONE').replace('NONE',np.nan).astype('string').ffill(limit=2).eq(d)&d.isin(['UP','DOWN'])
    cond=np.select([m.condition.eq('INSUFFICIENT'),recent.fillna(False).to_numpy(dtype=bool),changed,m.condition.eq('CONSOLIDATION_CANDIDATE'),m.condition.eq('PULLBACK_CANDIDATE')&d.eq(q.external_direction),m.condition.isin(['UPTREND','DOWNTREND'])&d.eq(q.external_direction)],['UNKNOWN','REVERSAL','TRANSITION','RANGE','PULLBACK','TREND'],default='UNKNOWN')
    return pd.DataFrame({'direction':d,'regime':cond,'break_event':v.break_event,'internal_direction':q.internal_direction,'efficiency':m.efficiency},index=f.index)

def allowed(group,side,d,regime,setup_regime,method):
    aligned=(d=='UP' and side==1) or (d=='DOWN' and side==-1)
    if group=='continuation': return aligned and regime in ('TREND','PULLBACK')
    if group=='reversal': return aligned and regime=='REVERSAL'
    if group=='range_rejection': return regime=='RANGE'
    if group=='fakeout': return regime=='RANGE' or (regime=='REVERSAL' and aligned)
    if group=='flip': return aligned and regime in ('TREND','PULLBACK','REVERSAL')
    if group=='breakout': return method!='Early' and (regime=='RANGE' or (aligned and regime in ('TREND','PULLBACK') and setup_regime=='RANGE'))
    return False

def metrics(g,minimum):
    closed=g[g.status.isin(['TP','SL'])]; n=len(closed); wr=100*closed.status.eq('TP').mean() if n else np.nan
    r=g.sort_values('exit_at').net_r.dropna(); eq=np.r_[0,r.cumsum()]; loss=-r.clip(upper=0).sum(); gain=r.clip(lower=0).sum()
    return dict(trades=len(g),completed=n,wins=int(closed.status.eq('TP').sum()),losses=int(closed.status.eq('SL').sum()),win_rate=wr,expiry=int(g.status.eq('TIMEOUT').sum()),open=int(g.status.eq('CENSORED').sum()),net_r=r.sum(),expectancy=r.mean(),profit_factor=gain/loss if loss else np.nan,drawdown_r=float(max(np.maximum.accumulate(eq)-eq)),screen='INSUFFICIENT' if n<minimum else 'REJECT' if wr<20 else 'SCREEN_PASS')

def run(frames,start,end,fee=.0004,slip=.0002,minimum=500,progress=lambda x:None,checkpoint=None):
    progress('Phase 1: frozen direction and provisional regime')
    contexts={}
    for role in ('direction','context','setup'):
        f=frames[role]; progress(f'Phase 1 context {role}: full {len(f)} candles'); q=context(f); cut=len(f)//2
        progress(f'Phase 1 context {role}: prefix {cut} candles'); pd.testing.assert_frame_equal(q.iloc[:cut],context(f.iloc[:cut]),check_dtype=False); contexts[role]=q
    f=frames['setup']; e=frames['entry']; ts=e.index.asi8//10**9; st=f.index.asi8//10**9
    d=f[['open','high','low','close']].copy(); d['timestamp']=st
    atr=pd.concat([f.high-f.low,(f.high-f.close.shift()).abs(),(f.low-f.close.shift()).abs()],axis=1).max(axis=1).rolling(14).mean().to_numpy()
    progress('Phase 2: scan existing pattern geometry')
    formations=scan_geometry(d,progress=lambda n,total:progress(f'Phase 2 scan {n}/{total}')) if checkpoint is None or not checkpoint.exists() else pd.read_pickle(checkpoint)
    if checkpoint is not None and not checkpoint.exists():
        tmp=checkpoint.with_suffix('.tmp'); formations.to_pickle(tmp); tmp.replace(checkpoint)
    progress('Route pattern groups and replay 5M execution')
    o,h,l,c=(e[k].to_numpy() for k in ('open','high','low','close')); rows=[]; decisions=[]; seen=set(); begin=int(start.timestamp()); finish=int(end.timestamp()); split=begin+int((finish-begin)*.7)
    events=[]
    for fid,p in enumerate(formations.itertuples()):
        for method,t,side in [('Early',p.detected_at,p.side),('Breakout',p.breakout_at,p.breakout_side),('Retest',p.retest_at,p.breakout_side)]:
            if pd.notna(t) and begin<t<=finish and side in (-1,1): events.append((int(t),fid,method,side,p))
    for count,(t,fid,method,side,p) in enumerate(sorted(events,key=lambda x:(x[0],x[1],x[2])),1):
            if count==1 or count%250==0 or count==len(events): progress(f"Replay {count}/{len(events)} · {p.pattern} · {method} · {len(rows)} candidates")
            group=CATALOG.get(p.pattern,'unknown')
            t=int(t); side=int(side); stamp=pd.Timestamp(t,unit='s',tz='UTC'); q=contexts['direction'].asof(stamp); ht=contexts['context'].asof(stamp); setup=contexts['setup'].asof(stamp)
            key=(p.overlap_group,method,side); reason='ELIGIBLE'
            if not allowed(group,side,q.direction,q.regime,setup.regime,method): reason='CONTEXT_MISMATCH'
            elif key in seen: reason='DUPLICATE_FORMATION'
            i=np.searchsorted(st,t); j=np.searchsorted(ts,t,side='right'); a=atr[i]; first=min(p.swing_indices)
            stop=float(f.low.iloc[first:i+1].min()-.25*a if side==1 else f.high.iloc[first:i+1].max()+.25*a)
            if reason=='ELIGIBLE':
                if j>=len(ts) or ts[j]>finish: reason='NO_NEXT_BAR'
                else:
                    entry=o[j]*(1+side*slip); risk=side*(entry-stop)
                    if not np.isfinite(risk) or not 0<risk<=4*a: reason='INVALID_OR_WIDE_STOP'
            base=dict(formation_id=fid,pattern=p.pattern,group=group,method=method,side=side,signal_at=t,direction=q.direction,regime=q.regime,context_4h=ht.direction,regime_4h=ht.regime,setup_regime=setup.regime)
            decisions.append(dict(base,reason=reason))
            if reason!='ELIGIBLE': continue
            seen.add(key); target=entry+side*2*risk; status='CENSORED'; raw=np.nan; k=j
            for k in range(j,min(j+72,len(ts))):
                if ts[k]>finish: k-=1; break
                if (l[k]<=stop if side==1 else h[k]>=stop): status='SL'; raw=min(o[k],stop) if side==1 else max(o[k],stop); break
                if (h[k]>=target if side==1 else l[k]<=target): status='TP'; raw=target; break
                if k==j+71: status='TIMEOUT'; raw=c[k]
            exitp=raw*(1-side*slip); net=(side*(exitp-entry)-fee*(entry+exitp))/risk
            rows.append(dict(base,entry_at=int(ts[j])-int((ts[1]-ts[0])),exit_at=int(ts[k]),entry=entry,sl=stop,tp=target,exit_price=exitp,status=status,net_r=net,sample='boundary_excluded' if t<=split<ts[k] else 'development' if t<=split else 'holdout'))
    cols=['formation_id','pattern','group','method','side','signal_at','direction','regime','context_4h','regime_4h','setup_regime','entry_at','exit_at','entry','sl','tp','exit_price','status','net_r','sample']; candidates=pd.DataFrame(rows,columns=cols); accepted=[]; audit=[]
    for _,g in candidates.groupby(['pattern','method','side']):
        a,b=enforce(g); accepted.append(a); audit.append(b)
    trades=pd.concat(accepted,ignore_index=True) if accepted else candidates.copy(); portfolio,pa=enforce(candidates)
    def summary(keys):
        return pd.DataFrame([dict(zip(keys,k if isinstance(k,tuple) else (k,)),**metrics(g,minimum)) for k,g in trades.groupby(keys)])
    catalog=pd.DataFrame([dict(pattern=p,group=g,detected=int((formations.pattern.eq(p)&formations.detected_at.between(begin+1,finish)).sum()),executed=int(trades.pattern.eq(p).sum())) for p,g in CATALOG.items()]);
    from phase2_lifecycle import analyze
    progress("Lifecycle analysis")
    lifecycle=analyze(trades,e,fee,slip,progress)
    return {**lifecycle,'phase1_states':pd.concat([q.assign(role=r).loc[lambda x:(x.index>start)&(x.index<=end)].reset_index(names='closed_at') for r,q in contexts.items()]),'catalog':catalog,'decisions':pd.DataFrame(decisions),'trades':trades,'execution_audit':pd.concat(audit,ignore_index=True) if audit else pd.DataFrame(),'pattern_summary':summary(['pattern','method','side','sample']),'group_summary':summary(['group','regime','direction','method','sample']),'portfolio':portfolio,'portfolio_audit':pa,'portfolio_summary':pd.DataFrame([metrics(portfolio,minimum)]),'formations':formations.loc[formations.detected_at.between(begin+1,finish)]}
