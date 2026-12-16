"""Directional lifecycle consuming only the current closed Phase 1 record."""
import numpy as np
import pandas as pd
from dataclasses import dataclass
from math import isfinite

DIRECTIONS={'bullish':1,'bearish':-1}
def name(sign):
    return {1:'bullish',-1:'bearish',0:'unknown'}[sign]

@dataclass
class Life:
    last:int=0
    pending:int=0
    wait:int=0
    first_after:bool=False
    peak:float=0.
    anchor:float=0.
    age:int=0
    trough:float=0.
    recovery:bool=False
    last_close:float=0.
    continuation_seen:bool=False

    def step(self,r):
        # Transform bearish legs to the same coordinate system as bullish legs.
        d=DIRECTIONS.get(r.trend,0)
        old=self.last
        price=r.close*d
        extreme=r.high if d==1 else -r.low
        event='none'; phase='none'; reversal='none'; depth=maximum=recovered=np.nan
        delay=np.nan;pb_age=0; impulse_start=impulse_end=np.nan
        post=False
        why=r.reason
        if not d:
            if old and not self.pending and r.reason=='protected_break':
                self.pending=-old; self.wait=0; event='reversal_candidate'
            if self.pending:
                reversal='potential_'+name(self.pending)
                if self.wait>=40:
                    event='reversal_unresolved';reversal='unresolved'
                    self.pending=0; self.last=0; self.first_after=False
                    why='No fresh directional structure in 40 bars'
                else:self.wait+=1
            self.age=0;self.recovery=False
            movement=reversal if reversal!='none' else ('consolidation' if r.trend=='sideways' or r.range_state=='independent_range_candidate' else r.trend)
        elif d!=old or self.pending or not self.peak:
            if self.pending:
                delay=self.wait
                if self.pending==d:
                    event='reversal_confirmed';reversal='confirmed_'+name(d);self.first_after=True
                    why='Protected structure broke and fresh opposite Dow structure formed'
                else:
                    event='false_reversal';reversal='failed_'+name(self.pending);self.first_after=False
                    why='Prior direction re-established after invalidation'
            else:
                event='trend_established'; self.first_after=False
            self.last=d; self.pending=self.wait=self.age=0
            self.anchor=d*r.protected_level; self.peak=extreme
            self.recovery=self.continuation_seen=False
            movement=event
        else:
            bos=r.major_smc==('BOS_up' if d==1 else 'BOS_down')
            if not self.age:
                # Test against the prior extreme, not an assumed intrabar order.
                if isfinite(r.prev_atr) and r.prev_atr>0 and self.peak-price>=r.prev_atr and price<d*self.last_close and self.peak>self.anchor:
                    self.age=1; self.trough=price; self.recovery=False
                    event='pullback_start'
                else:
                    self.peak=max(self.peak,extreme)
                    if bos or r.reason=='continuation_break':
                        event='continuation';self.continuation_seen=True
                        self.anchor=d*r.protected_level
            else:self.age+=1
            if self.age:
                post=self.first_after
                pb_age=self.age
                self.trough=min(self.trough,price)
                impulse_start=self.anchor*d; impulse_end=self.peak*d
                depth=100*max(0,self.peak-price)/(self.peak-self.anchor)
                maximum=100*(self.peak-self.trough)/(self.peak-self.anchor)
                recovered=min(100.,100*(price-self.trough)/(self.peak-self.trough))
                if price>self.peak:
                    phase='completed';event='reversal_continuation' if post else 'pullback_completed'
                    why='Close cleared the frozen pre-pullback extreme'
                    self.peak=extreme;self.anchor=d*r.protected_level
                    self.age=0;self.first_after=False;self.recovery=False;self.continuation_seen=True
                elif recovered>=50:
                    phase='recovery'
                    if not self.recovery:event='recovery_started'
                    self.recovery=True;why='At least half the close-based pullback recovered'
                else:
                    phase='retracement' if self.age>1 else 'starting'
                    self.recovery=False;why='Countertrend close moved at least one prior ATR from the leg extreme'
            if phase=='completed' or event=='continuation':movement=name(d)+'_continuation'
            elif phase!='none':
                movement=('post_reversal_' if post else '')+name(d)+('_recovery' if phase=='recovery' else '_pullback')
            elif r.range_state=='trend_pause':movement='consolidation_in_trend'
            elif r.exhaustion:movement='exhaustion_candidate'
            elif r.weakening:movement='weakening'
            else:movement=name(d)+'_trend'
        self.last_close=r.close
        return (name(old),movement,event,reversal,delay,phase,pb_age,post,impulse_start,impulse_end,depth,maximum,recovered,why)

def enrich(q):
    q=q.copy()
    q['prev_atr']=q.atr.shift()
    sign=q.trend.map(DIRECTIONS)
    aligned=q.close.diff(10)*sign
    path=q.close.diff().abs().rolling(10).sum()
    q['strength_pct']=(100*aligned/path.replace(0,np.nan)).clip(0,100)
    q['strength']=np.select([q.strength_pct.isna(),q.strength_pct.ge(60),q.strength_pct.ge(30)],['unknown','strong','moderate'],default='weak')
    same=q.trend.eq(q.trend.shift(5)) & sign.notna()
    q['weakening']=same & q.strength_pct.shift(5).ge(30) & (q.strength_pct.shift(5)-q.strength_pct).ge(20)
    rejecting=((sign.eq(1)&q.high.ge(q.high.shift().rolling(10).max())&q.close.lt(q.open)) |
               (sign.eq(-1)&q.low.le(q.low.shift().rolling(10).min())&q.close.gt(q.open)))
    q['exhaustion']=same & rejecting & (sign*q.momentum_atr.shift()).ge(1) & (sign*q.acceleration).lt(0)
    state=Life()
    columns='prior_direction movement lifecycle_event reversal reversal_delay pullback_phase pullback_bars post_reversal leg_origin leg_extreme retracement_pct max_depth_pct recovery_pct lifecycle_reason'.split()
    life=pd.DataFrame([state.step(r) for r in q.itertuples()],columns=columns,index=q.index)
    return q.join(life)
