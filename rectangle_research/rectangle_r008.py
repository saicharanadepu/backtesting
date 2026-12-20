"""R008: causal rectangle maturity lifecycle with frozen boundaries; frozen Phase 1 is read-only."""
from dataclasses import dataclass
from pathlib import Path
import argparse
import numpy as np
import pandas as pd

@dataclass(frozen=True)
class Rules:
    min_width_atr: float=2.0
    max_width_atr: float=12.0
    touch_atr: float=.55
    touch_width: float=.18
    min_leg_width: float=.70
    breakout_atr: float=.25
    touches_per_side: int=2
    max_slope_width: float=.50
    max_third_drift_width: float=.35
    min_half_occupancy: float=.20
    max_leg_time_fraction: float=.60

FIELDS=['rectangle_id','at','event','side','lower','upper','source','anchor_origins','anchor_confirmations','prior_15m','prior_1h','prior_4h','current_1h','current_4h','strategy_id','maturity','upper_touches','lower_touches','maturity_at']

def candidate(anchors,bars,atr,now,rules):
    """Only confirmed events given to this function; origin is never a signal time."""
    ordered=sorted(anchors,key=lambda x:x[0])
    # Actual origin ordering; deduplicate micro/minor same pivot and collapse consecutive same-side extremes.
    compact=[]
    for e in ordered:
        if compact and compact[-1][0]==e[0]:
            if compact[-1][1]!=e[1]:return None
            continue
        if compact and compact[-1][1]==e[1]:
            if (e[2]-compact[-1][2])*(1 if e[1]=='high' else -1)>0:compact[-1]=e
        else:compact.append(e)
    n=2*rules.touches_per_side
    if len(compact)<n:return None
    seq=compact[-n:]
    # A new confirmation must be an anchor, not merely a late duplicate of an old event.
    if max(e[3] for e in seq)!=now:return None
    hi=[e[2] for e in seq if e[1]=='high'];lo=[e[2] for e in seq if e[1]=='low']
    upper,lower=float(np.median(hi)),float(np.median(lo));width=upper-lower
    if not rules.min_width_atr*atr<=width<=rules.max_width_atr*atr:return None
    tolerance=min(rules.touch_atr*atr,rules.touch_width*width)
    if max(np.ptp(hi),np.ptp(lo))>tolerance:return None
    if min(abs(y[2]-x[2]) for x,y in zip(seq,seq[1:]))<rules.min_leg_width*width:return None
    # All closes within the candidate from real first pivot, not delayed confirmation.
    view=bars.loc[seq[0][0]:now]
    if (view.close.gt(upper+rules.breakout_atr*atr)|view.close.lt(lower-rules.breakout_atr*atr)).any():return None
    # Price must rotate across the midline between independent alternating pivots.
    midpoint=(upper+lower)/2
    for x,y in zip(seq,seq[1:]):
        leg=bars.loc[x[0]:y[0],'close']
        if not (leg.min()<midpoint<leg.max()):return None
    # Independent range-shape checks: normalized by rectangle width and elapsed span,
    # never by a fixed candle count. Settings are development hypotheses.
    close=view.close.to_numpy()
    if len(close)<3:return None
    fitted_move=np.polyfit(np.linspace(0,1,len(close)),close,1)[0]/width
    thirds=np.array_split(close,3)
    robust_drift=(np.median(thirds[-1])-np.median(thirds[0]))/width
    balance=min(np.mean(close>midpoint),np.mean(close<midpoint))
    stamps=np.array([e[0].value for e in seq])
    span=stamps[-1]-stamps[0]
    if span<=0:return None
    max_leg_time=np.diff(stamps).max()/span
    if abs(fitted_move)>rules.max_slope_width or abs(robust_drift)>rules.max_third_drift_width or balance<rules.min_half_occupancy or max_leg_time>rules.max_leg_time_fraction:return None
    dispersion=float((np.ptp(hi)+np.ptp(lo))/width)
    return seq,lower,upper,dispersion

def advance_maturity(r, new_events, bars, atr, now, rules):
    """Count new confirmed independent zone reactions without moving boundaries.

    Returns True only at the first fully mature close. A same-side repeat or a
    cross-scale duplicate cannot count; an interior swing does not reset a zone.
    A later-confirmed old pivot is never inserted into history.
    """
    width=r['upper']-r['lower']
    tol=min(rules.touch_atr*atr,rules.touch_width*width)
    midpoint=(r['upper']+r['lower'])/2
    for e in sorted(new_events,key=lambda x:(x[0],x[4]!='minor')):
        origin,side,price,confirmed,scale=e
        if origin<=r['last_origin'] or confirmed!=now or side==r['last_side']:continue
        if any(x[0]==origin and x[1]!=side for x in new_events):continue
        boundary=r['upper'] if side=='high' else r['lower']
        if abs(price-boundary)>tol:continue
        leg=bars.loc[r['last_origin']:origin,'close']
        if not (leg.min()<midpoint<leg.max()):continue
        r['touches'][side]+=1
        r['last_origin']=origin
        r['last_side']=side
        r['touch_log'].append(e)
    if r['maturity_at'] is None and min(r['touches'].values())>=3:
        r['maturity_at']=now
        return True
    return False

def detect(bars,origins,phases,rules=Rules()):
    if not bars.index.equals(origins.index) or not bars.index.equals(phases[0].index):raise ValueError('15m timestamp mismatch')
    for frame in [bars,origins,*phases]:
        if not frame.index.is_monotonic_increasing or not frame.index.is_unique:raise ValueError('Invalid chronological index')
    if not bars.index.to_series().diff().dropna().eq(pd.Timedelta(minutes=15)).all():raise ValueError('Noncontinuous close data')
    if not np.isfinite(bars[['open','high','low','close','volume']]).all().all():raise ValueError('Invalid OHLCV')
    prev=bars.close.shift()
    atr=pd.concat([bars.high-bars.low,(bars.high-prev).abs(),(bars.low-prev).abs()],axis=1).max(axis=1).ewm(span=14,min_periods=14,adjust=False).mean().shift()
    events={}
    for scale in ['minor','micro']:
        for side in ['high','low']:
            price=origins[f'{scale}_{side}_price'];mask=price.notna()
            for t,p,o in zip(price.index[mask],price[mask],origins.loc[mask,f'{scale}_{side}_origin']):
                if pd.isna(o) or o>=t or o not in bars.index:raise ValueError('Invalid pivot origin')
                if not np.isclose(bars.at[o,side],p,rtol=1e-10,atol=1e-8):raise ValueError('Origin price mismatch')
                events.setdefault(t,[]).append((o,side,float(p),t,scale))
    def trend(q,t,strict=False):
        i=q.index.searchsorted(t,side='left' if strict else 'right')-1
        return str(q.trend.iloc[i]) if i>=0 else 'unknown'
    rows=[];pool=[];active=None;last_end=None
    def emit(t,kind,side,r):
        d={1:'bullish',-1:'bearish',0:'neutral'}[side]
        p15,p60,p240=[trend(q,r['seq'][0][0],True) for q in phases]
        c60,c240=trend(phases[1],t),trend(phases[2],t)
        match=side!=0 and p15==d and p60==d and c60==d and c240!=({1:'bearish',-1:'bullish'}[side])
        sid=('RECT-BULL-BR' if side==1 else 'RECT-BEAR-BR') if kind=='breakout' and match else 'RECT-FAKEOUT' if kind=='false_breakout' else 'RECT-RETEST' if kind=='retest' else ''
        rows.append(dict(rectangle_id=r['id'],at=t,event=kind,side=side,lower=r['lower'],upper=r['upper'],source=r['source'],
                         anchor_origins='|'.join(str(e[0]) for e in r['seq']),anchor_confirmations='|'.join(str(e[3]) for e in r['seq']),
                         prior_15m=p15,prior_1h=p60,prior_4h=p240,current_1h=c60,current_4h=c240,strategy_id=sid,
                         maturity='mature' if r['maturity_at'] is not None else 'developing',
                         upper_touches=r['touches']['high'],lower_touches=r['touches']['low'],
                         maturity_at=r['maturity_at']))
    for i,c in enumerate(bars.itertuples()):
        t=c.Index;a=atr.iat[i]
        if not np.isfinite(a) or a<=0:continue
        if active:
            r=active;u,l=r['upper'],r['lower'];gap=rules.breakout_atr*a
            if r['break']:
                side=r['break'];level=u if side==1 else l
                if side*(c.close-level)<-gap:emit(t,'false_breakout',-side,r);active=None
                elif (c.low<=level+gap if side==1 else c.high>=level-gap) and side*(c.close-level)>gap:emit(t,'retest',side,r);active=None
                elif side*(c.close-level)>=u-l:emit(t,'retest_expired',side,r);active=None
            else:
                side=1 if c.close>u+gap else -1 if c.close<l-gap else 0
                if side:r['break']=side;emit(t,'breakout',side,r)
                else:
                    up=c.high>u+gap and c.close<u;down=c.low<l-gap and c.close>l
                    if up!=down:emit(t,'false_breakout',-1 if up else 1,r);active=None
                    elif up and down:emit(t,'ambiguous_sweep',0,r);active=None
                    elif t in events and advance_maturity(r,events[t],bars,a,t,rules):
                        emit(t,'rectangle_matured',0,r)
            if active is None:pool=[];last_end=t
            continue
        if t not in events:continue
        for e in events[t]:
            if last_end is None or e[0]>last_end:pool.append(e)
        # Bound storage by number of confirmed events, not elapsed candle count.
        # Independent streams permit small-scale rectangles without forcing micro noise into minor geometry.
        pool=pool[-32:]
        choices=[]
        for source in ('minor','micro','hybrid'):
            seq=[e for e in pool if source=='hybrid' or e[4]==source]
            r=candidate(seq,bars,a,t,rules)
            if r is not None:choices.append((r[3],source,r))
        if not choices:continue
        _,source,(seq,l,u,_)=min(choices,key=lambda x:(x[0],x[1]!='minor',x[1]!='micro'))
        active=dict(id=str(t),lower=l,upper=u,seq=seq,source=source,
                    touches={'high':sum(e[1]=='high' for e in seq),'low':sum(e[1]=='low' for e in seq)},
                    last_origin=seq[-1][0],last_side=seq[-1][1],touch_log=list(seq),maturity_at=None)
        active['break']=0;emit(t,'rectangle_confirmed',0,active)
    return pd.DataFrame(rows,columns=FIELDS)

def run(report,origin_csv,out,rules=Rules()):
    if not pd.read_csv(report/'issues.csv').empty:raise ValueError('Frozen Phase 1 prefix audit failed')
    b=pd.read_csv(report/'price15.csv',parse_dates=['utc_close']).set_index('utc_close')
    p=[pd.read_csv(report/f'bars__{tf}_Q143_quality.csv',parse_dates=['timestamp']).set_index('timestamp') for tf in (15,60,240)]
    o=pd.read_csv(origin_csv,parse_dates=['timestamp']).set_index('timestamp')
    for col in o:
        if col.endswith('_origin'):o[col]=pd.to_datetime(o[col],utc=True)
    r=detect(b,o,p,rules);r.to_csv(out,index=False);return r
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('report',type=Path);p.add_argument('origins',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    print(run(a.report,a.origins,a.out).event.value_counts())
