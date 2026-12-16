"""Unified closed-candle research. No execution or date-specific parameters."""
import numpy as np
import pandas as pd
from structure133 import structure
from quality133 import QUALITY,qualified
from phase128 import minutes,score,TIMEFRAMES,METHODS,FIELDS,swing_bars
from phase127 import ranges
from swing131 import inspect,explain,ADAPT
from promotion134 import PROMOTE,promote
METHODS=(PROMOTE,QUALITY,ADAPT,)+tuple(METHODS)

CONFIGS=(('base',20,.25),('long',40,.25),('loose',20,.35))

def recognize(b,method):
    """Exactly one row per close. Alternate range measurements never vote twice."""
    if method not in METHODS or b.empty: raise ValueError('Select a method and complete candles')
    if method==PROMOTE:
        swings,audit=qualified(b)
        base=structure(b,QUALITY,swings)
        swings,audit=promote(b,base,swings,audit)
        x=structure(b,method,swings)
        x['reference_trend']=base.trend
        x['reference_smc']=base.major_smc
        x['reference_mss20']=base.major_track20_signal
    elif method==QUALITY:
        swings,audit=qualified(b)
        x=structure(b,method,swings)
    elif method in (ADAPT,'E_displacement'):
        swings,audit=inspect(b,method==ADAPT)
        x=structure(b,method,swings if method==ADAPT else None)
    else:
        x=structure(b,method)
        _,audit=inspect(b,False)
        audit=audit.filter(regex='^micro_')

    prior=b.close.shift()
    tr=pd.concat([b.high-b.low,(b.high-prior).abs(),(b.low-prior).abs()],axis=1).max(axis=1)
    atr=tr.rolling(14).mean()
    context=pd.DataFrame({'direction':x.trend,'atr':atr},index=b.index)
    out=x.join(b[['open','high','low','volume']])
    out['atr']=atr
    out['momentum_atr']=b.close.diff(5)/atr.shift().replace(0,np.nan)
    out['relative_volume']=b.volume/b.volume.shift().rolling(20).mean().replace(0,np.nan)
    for name,w,e in CONFIGS:
        r=ranges(b,context,w,e).drop(columns=['direction','close'])
        r=r.rename(columns={'state':'range_state','event':'range_event'})
        if name!='base': r=r.add_prefix(name+'_')
        out=out.join(r)
    # Trend and range are separate observations. Never infer a reversal from a range break.
    out['structure_context']=out.context
    out['context']=np.select([
        out.context.eq('invalidation'),out.range_event.eq('failed_break_reclaim'),
        out.range_event.eq('outside_persisted'),out.range_state.eq('break_pending'),
        out.range_state.eq('trend_pause'),out.range_state.eq('independent_range_candidate')],
        ['invalidation','failed_break_reclaim','outside_persisted','break_pending','trend_pause','range_candidate'],
        default=out.structure_context)
    out.index.name='timestamp'
    return explain(out,audit)

def walk(m,tf,method,start,end,folds=4,ledger=None):
    """Expanding history, disjoint recorded windows. Use folds=None for one close per step."""
    if tf not in TIMEFRAMES or start>=end: raise ValueError('Invalid timeframe or dates')
    last=m.index[-1]+pd.Timedelta(minutes=1)
    if end>last: raise ValueError('Missing minute coverage through cutoff')
    # UTC bins, weekly bars anchored Monday.
    anchor=pd.Timestamp('1970-01-05',tz='UTC')
    period=pd.Timedelta(minutes=tf)
    final=anchor+((end-anchor)//period)*period
    first=anchor+((start-anchor)//period+1)*period
    first=max(first,anchor+(-((anchor-m.index[0])//period)+1)*period)
    if first>final: return
    n=int((final-first)//period)+1
    previous=None
    for j,part in enumerate(np.array_split(np.arange(n),n if folds is None else min(folds,n)),1):
        cutoff=first+int(part[-1])*period
        bars=swing_bars(m.loc[m.index<cutoff],tf)
        if bars.empty or bars.index[-1]!=cutoff: raise ValueError('Incomplete candle at '+str(cutoff))
        current=recognize(bars,method)
        if previous is not None:
            pd.testing.assert_frame_equal(previous,current.loc[:previous.index[-1]],check_exact=True,check_dtype=False,check_freq=False)
        new=current.loc[first+int(part[0])*period:cutoff].copy()
        if len(new)!=len(part) or not new.index.is_unique: raise ValueError('Missing or duplicate closes')
        check=dict(tf=tf,method=method,fold=j,first_close=new.index[0],cutoff=cutoff,
                   bars=len(new),previous_rows_checked=0 if previous is None else len(previous),passed=True)
        if ledger is not None:
            from ledger134 import append
            prior_rows,added=append(ledger[0],tf,method,current.loc[first:cutoff,['open','high','low','close','volume']],current.loc[first:cutoff],ledger[1]+'/'+str(m.index[0]))
            check.update(verified=prior_rows,appended=added)
        previous=current
        yield new,check

def replay(m,tf,method,start,end,folds=4,ledger=None):
    pieces=[]; checks=[]
    for q,check in walk(m,tf,method,start,end,folds=folds,ledger=ledger):
        pieces.append(q); checks.append(check)
    if not pieces: return None,[],None
    out=pd.concat(pieces,verify_integrity=True)
    return out,checks,out.tail(1)
