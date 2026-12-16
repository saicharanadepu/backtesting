"""Frozen experimental rules. No outcomes or dates enter recognition."""
from swing131 import inspect
import pandas as pd
import numpy as np
QUALITY='Q133_structure'
def qualified(b):
    s,a=inspect(b,True)
    for side,sign in [('high',1),('low',-1)]:
        # A pivot is tested at t, five bars after its formation.
        v=b[side]*sign
        swing=a[side+'_test'].eq('confirmed')
        strong=a[side+'_move'].ge(2.5)
        fresh=v.shift(5).gt(v.shift(6).rolling(20).max())
        travel=b.close.diff().abs().rolling(5).sum()
        efficiency=sign*(b.close.shift(5)-b.close)/travel.replace(0,np.nan)
        orderly=efficiency.ge(.5)
        points=strong.astype(int)*2+fresh.astype(int)+orderly.astype(int)
        a[side+'_points']=points.where(swing)
        a[side+'_new_extreme']=fresh & swing
        a[side+'_efficiency']=efficiency.where(swing)
        a[side+'_class']=np.select([swing & strong,swing & fresh & orderly,swing],
            ['structural','adaptive structural','internal only'],default='')
        internal=swing & points.lt(2)
        a.loc[internal,side+'_test']='internal only'
        a.loc[internal,'major_'+side+'_price']=np.nan
        remove=s.scale.eq('major') & s.side.eq(side) & s.confirmed_at.isin(b.index[internal])
        s=s.loc[~remove].copy()
    # Recompute labels against the retained sequence only.
    prev=s.groupby(['scale','side']).price.shift()
    delta=s.price-prev
    s['classification']=np.select([prev.isna(),delta.abs().le(s.price.abs()*.0001),s.side.eq('high') & delta.gt(0),s.side.eq('high'),delta.gt(0)],['INITIAL','EQUAL','HH','LH','HL'],default='LL')
    return s.reset_index(drop=True),a

def track(b,ev,period):
    """One pending setup per scale. All transitions emitted at the current close."""
    grouped={t:list(g.itertuples()) for t,g in ev.groupby('time')}
    pending=None
    rows=[]
    for i,(t,c) in enumerate(zip(b.index,b.close)):
        action=[]; signal='none'; age=0; origin=pd.NaT
        if pending is not None:
            j,e=pending; age=i-j; origin=e.time
            if (c<e.level if e.side=='high' else c>e.level):
                action.append('level lost');pending=None
        for r in grouped.get(t,()):
            if r.choch_class=='major_invalidation_candidate':
                if pending is not None: action.append('superseded')
                pending=(i,r); age=0; origin=t;action.append('opened')
            elif pending is not None and r.event=='BOS' and r.side==pending[1].side:
                j,e=pending
                if r.choch_class!='continuation': action.append('not continuation')
                elif r.confirmed_at<=e.time or r.pivot_close<=e.pivot_close: action.append('stale pivot')
                elif i>j:
                    signal='up' if r.side=='high' else 'down'
                    action.append('confirmed');pending=None
        if pending is not None and age>=period:
            action.append('expired');pending=None
        rows.append((signal,' | '.join(action) or ('waiting' if pending else ''),age,origin))
    out=pd.DataFrame(rows,index=b.index,columns=['signal','reason','age','origin'])
    out['origin']=pd.to_datetime(out.origin,utc=True)
    return out
