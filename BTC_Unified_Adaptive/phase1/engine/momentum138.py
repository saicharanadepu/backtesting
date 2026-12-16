"""Event-driven structure. Elapsed bars are measured, never used as deadlines."""
import numpy as np
import pandas as pd
from phase121 import COLS

METHOD='M138_momentum'

def features(b):
    # Activity-weighted recursion. The current move is scaled by previously known noise.
    rows=[]
    prev=None; noise=flow=travel=volume=0.
    for r in b.itertuples():
        prior=r.open if prev is None else prev
        delta=r.close-prior
        tr=max(r.high-r.low,abs(r.high-prior),abs(r.low-prior))
        floor=max(abs(prior)*1e-9,1e-12)
        scale=max(noise if noise>0 else tr,floor)
        shock=abs(delta)/(abs(delta)+scale)
        alpha=.06+.44*shock
        change=delta/scale
        old=flow/max(travel,floor)
        flow+=alpha*(delta-flow);travel+=alpha*(abs(delta)-travel)
        efficiency=flow/max(travel,floor)
        momentum=.55*efficiency+.45*np.tanh(change)
        ratio=tr/scale
        rv=r.volume/volume if volume>0 else np.nan
        noise=tr if noise==0 else noise+alpha*(tr-noise)
        volume=r.volume if volume==0 else volume+alpha*(r.volume-volume)
        rows.append((scale,momentum,efficiency,efficiency-old,ratio,rv,change))
        prev=r.close
    f=pd.DataFrame(rows,index=b.index,columns=['atr','momentum','signed_efficiency','acceleration','compression_ratio','relative_volume','move_units'])

    # Reference distributions stop at the preceding closed candle.
    def prior(x,p,seed):
        return x.expanding().quantile(p).shift().fillna(seed)
    power=f.momentum.abs()
    efficiency=f.signed_efficiency.abs()
    noise=1-efficiency
    accel=np.sign(f.momentum)*f.acceleration
    f['momentum_gate']=prior(power,.30,.12)*(1+.30*noise-.20*accel).clip(.65,1.5)
    f['quiet_gate']=prior(power,.60,.3)
    f['efficiency_gate']=prior(efficiency,.65,.4)
    f['impulse_gate']=prior(power,.75,.5)
    f['break_gate']=prior(power,.45,.2)
    f['break_units']=prior(f.move_units.abs(),.70,.6)*(1-power*.5)
    # Completed runs of close changes provide a swing-independent reference.
    direction=np.sign(b.close.diff()).replace(0,np.nan).ffill().fillna(0)
    turn=direction.ne(direction.shift())
    run=b.close.diff().abs().groupby(turn.cumsum()).cumsum()
    completed=(run/f.atr).shift().where(turn)
    f['run_units']=prior(completed,.75,1.).clip(.25,5)
    f['sensitivity']=(f.run_units**.5*(1+.25*noise-.25*accel)*
        f.compression_ratio.clip(.25,4)**.15/(1+power)).clip(.2,3)
    return f

def swings(b,f):
    a=pd.DataFrame(index=b.index)
    events=[]
    for scale in ('micro','minor','major'):
        if scale=='micro':
            threshold=f.sensitivity
        else:
            # Learn from confirmed micro legs only. Shift excludes the current decision.
            if scale=='minor':
                p=a.micro_high_price.combine_first(a.micro_low_price)
                strength=(p-p.ffill().shift()).abs()/f.atr
                a['prior_leg']=strength.shift().ffill()
                for key,quantile in [('minor',.35),('major',.8)]:
                    ref=strength.expanding().quantile(quantile).shift().fillna(f.run_units)
                    recent=a.prior_leg.fillna(ref)
                    a[key+'_reference']=(ref*.8+recent.clip(upper=ref*2)*.2).clip(.1,12)
            threshold=f.sensitivity*(1+a[scale+'_reference']**.5)
            if scale=='major':
                threshold=np.maximum(threshold,a.minor_threshold+f.sensitivity*f.run_units**.5)
        a[scale+'_threshold']=threshold
        required_values=threshold.to_numpy()
        gates=f.momentum_gate.to_numpy()
        # Search both directions until first confirmation, then alternate extremes.
        side=0; hi=lo=None
        data={k:np.full(len(b),np.nan) for k in ['high','low','delay','required','distance']}
        origins={'high':[pd.NaT]*len(b),'low':[pd.NaT]*len(b)}
        dev={'high':np.full(len(b),np.nan),'low':np.full(len(b),np.nan)}
        for i,(h,l,c,u,m) in enumerate(zip(b.high,b.low,b.close,f.atr,f.momentum)):
            if hi is None or h>hi[0]:
                hi=(h,i,u)
                if side>=0:dev['high'][i]=h
            if lo is None or l<lo[0]:
                lo=(l,i,u)
                if side<=0:dev['low'][i]=l
            # Require an actual counter-move away from a prior wick. Same-bar order is unknown.
            sign=1 if m<0 else -1
            if side and side!=sign:continue
            p,j,unit=hi if sign==1 else lo
            if i==j or m==0 or abs(m)<gates[i]:continue
            dist=sign*(p-c)/max(unit,u*.65)
            required=required_values[i]
            if dist<required:continue
            k='high' if sign==1 else 'low'
            data[k][i]=p;origins[k][i]=b.index[j]
            data['delay'][i]=i-j;data['required'][i]=required;data['distance'][i]=dist
            if scale!='micro':
                events.append((b.index[j],b.index[i],k,p,scale,dist,i-j,'confirmed'))
            side=-sign
            if sign==1:
                # Retain the actual opposite extreme since the last pivot.
                v=b.low.iloc[j+1:i+1].to_numpy();pos=j+1+int(v.argmin())
                lo=(b.low.iat[pos],pos,f.atr.iat[pos]);hi=None
            else:
                v=b.high.iloc[j+1:i+1].to_numpy();pos=j+1+int(v.argmax())
                hi=(b.high.iat[pos],pos,f.atr.iat[pos]);lo=None
        a[scale+'_delay']=data['delay']
        at=np.flatnonzero(np.isfinite(data['delay']))
        span=np.full(len(b),np.nan)
        span[at[1:]]=np.diff(at-data['delay'][at])
        a[scale+'_span']=span
        for k in ['high','low']:
            a[scale+'_'+k+'_price']=data[k]
            a[scale+'_'+k+'_origin']=pd.to_datetime(origins[k],utc=True)
            if scale=='major':
                mask=np.isfinite(data[k])
                a['developing_'+k]=dev[k]
                a[k+'_origin']=a[scale+'_'+k+'_origin']
                a[k+'_test']=np.where(mask,'confirmed','')
                a[k+'_tested_price']=data[k]
                a[k+'_move']=np.where(mask,data['distance'],np.nan)
                a[k+'_required']=np.where(mask,data['required'],np.nan)
    s=pd.DataFrame(events,columns=COLS)
    for col in ['confirmed_at','pivot_close']:s[col]=pd.to_datetime(s[col],utc=True)
    return s.sort_values(['confirmed_at','pivot_close','side']).reset_index(drop=True),a

def ranges(b,q):
    high=low=None; h=l=np.nan; start=pending=None; direction=0; rid=0
    rows=[]
    for i,r in enumerate(q.itertuples()):
        c=r.close;u=r.atr;m=r.momentum;eff=abs(r.signed_efficiency)
        event='none';resolve=False;distance=np.nan
        if start is None:
            if pd.notna(r.minor_high_price):high=r.minor_high_price
            if pd.notna(r.minor_low_price):low=r.minor_low_price
            if high is not None and low is not None and low<=c<=high and 0<high-low<=6*u and eff<=r.efficiency_gate and abs(m)<=r.quiet_gate:
                start=i;rid+=1;h=high;l=low;event='range_start'
        elif pending is None:
            if c>h or c<l:
                pending=i;direction=1 if c>h else -1
                event='break_up' if direction==1 else 'break_down'
        else:
            distance=direction*(c-(h if direction==1 else l))/u
            if distance<=0:
                if l<=c<=h:
                    event='failed_break_reclaim'
                else:
                    direction=-direction;pending=i
                    event='break_up' if direction==1 else 'break_down'
            elif direction*m>r.break_gate and distance>=r.break_units:
                event='outside_persisted';resolve=True
        age=i-start+1 if start is not None else 0
        delay=i-pending if pending is not None else 0
        if event=='failed_break_reclaim':pending=None
        state='outside_range' if start is None or resolve else 'break_pending' if pending is not None else 'trend_pause' if r.trend in ('bullish','bearish') else 'independent_range_candidate'
        rows.append((state,event,h,l,age,delay,rid if age else 0,distance))
        if resolve:
            high=low=start=pending=None;h=l=np.nan
    return pd.DataFrame(rows,index=b.index,columns=['range_state','range_event','upper','lower','age','bars_after_break','range_id','break_distance'])

def shift_events(b,ev,f):
    groups={t:list(g.itertuples()) for t,g in ev.groupby('time')}
    pending=None;rows=[]
    for i,(t,c,m) in enumerate(zip(b.index,b.close,f.momentum)):
        action='';signal='none';age=0;origin=pd.NaT
        if pending:
            j,e,sign=pending;age=i-j;origin=e.time
            if sign*(c-e.level)<0:
                action='level reclaimed';pending=None
            else:action='waiting'
        for r in groups.get(t,[]):
            if r.choch_class=='major_invalidation_candidate':
                action='replaced' if pending else 'opened'
                pending=(i,r,1 if r.side=='high' else -1);origin=t;age=0
            elif pending and r.side==pending[1].side and r.event=='BOS':
                j,e,sign=pending
                if r.confirmed_at<=e.time or r.pivot_close<=e.pivot_close:action='stale pivot'
                elif sign*m<=0:action='opposing momentum'
                elif r.choch_class=='continuation':
                    action='confirmed';signal='up' if sign==1 else 'down';pending=None
        rows.append((signal,action,age,origin))
    out=pd.DataFrame(rows,index=b.index,columns=['mss','audit','mss_age','mss_origin'])
    out['mss_origin']=pd.to_datetime(out.mss_origin,utc=True)
    return out

def duration_stats(q,tf):
    for measure,col in [
        ('major swing',q.major_span),('minor swing',q.minor_span),('micro swing',q.micro_span),
        ('major confirmation',q.major_delay),('minor confirmation',q.minor_delay),
        ('micro confirmation',q.micro_delay),('range',q.loc[q.range_event.eq('outside_persisted'),'age']),
        ('break resolution',q.loc[q.range_event.isin(['outside_persisted','failed_break_reclaim']),'bars_after_break']),
        ('pullback',q.loc[q.pullback_phase.eq('completed'),'pullback_bars']),
        ('reversal confirmation',q.loc[q.lifecycle_event.eq('reversal_confirmed'),'reversal_delay']),
        ('major MSS',q.loc[q.major_mss.isin(['up','down']),'major_mss_age'])]:
        x=col.dropna()
        yield dict(tf=tf,measure=measure,count=len(x),minimum=x.min(),median=x.median() if len(x) else None,maximum=x.max(),distinct=x.nunique())
