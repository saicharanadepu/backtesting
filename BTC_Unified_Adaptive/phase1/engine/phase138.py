"""Phase 1.38. Momentum-based structure and prior comparison methods."""
from phase134 import recognize as baseline, METHODS, CONFIGS, minutes, FIELDS as base_fields, np,pd
from timeframe135 import TIMEFRAMES, bars as aggregate, parse
from lifecycle135 import enrich
FIELDS=base_fields+['movement','lifecycle_event','reversal','pullback_phase','strength','range_state','weakening','exhaustion']
from momentum138 import METHOD,features,swings,ranges
from structure138 import structure
from lifecycle137 import enrich as dynamic_life
METHODS=(METHOD,)+tuple(METHODS)
def recognize(b,method):
    if method!=METHOD:return enrich(baseline(b,method))
    f=features(b)
    pivots,a=swings(b,f)
    from replay_memory import extend
    q=structure(b,pivots,f)
    for extra in (b[['open','high','low','volume']],f,a):q=extend(q,extra)
    q=extend(q,ranges(b,q))
    q['structure_context']=q.context
    q['volatility']=np.select([q.compression_ratio.lt(.7),q.compression_ratio.gt(1.3)],['compression','expansion'],default='neutral')
    q['impulse']=np.select([q.momentum.gt(q.impulse_gate),q.momentum.lt(-q.impulse_gate)],['bullish pressure','bearish pressure'],default='mixed')
    q['context']=q.context.mask(q.range_state.ne('outside_range') & q.context.ne('invalidation'),q.range_state)
    q.index.name='timestamp'
    return dynamic_life(q)

def score(q,labels,tf,method):
    labels=labels.loc[labels.tf==tf].copy()
    labels.index=pd.to_datetime(labels.timestamp,utc=True)
    if labels.index.has_duplicates: raise ValueError('Duplicate chart labels')
    if not labels.index.isin(q.index).all(): raise ValueError('Labels must match exact candle closes')
    rows=[]
    for field in FIELDS:
        if field not in labels: continue
        actual=labels[field].dropna().astype(str)
        pred=q[field].reindex(actual.index).fillna('unavailable').astype(str)
        for cls in sorted(set(actual)|set(pred)):
            tp=int(((actual==cls)&(pred==cls)).sum())
            n=int((pred==cls).sum()); support=int((actual==cls).sum())
            rows.append(dict(tf=tf,method=method,field=field,label=cls,support=support,predicted=n,correct=tp,
                precision=tp/n if n else None,recall=tp/support if support else None))
    return rows

def walk(m,tf,method,start,end,folds=4,ledger=None):
    tf=parse(tf)
    if start>=end or m.empty or end>m.index[-1]+pd.Timedelta(minutes=1): raise ValueError('Invalid interval or missing history')
    m=m.loc[m.index<end]
    if m.empty:return
    eligible=aggregate(m,tf).index
    eligible=eligible[(eligible>start)&(eligible<=end)]
    n=len(eligible)
    if not n:return
    first=eligible[0]
    previous=None
    for j,part in enumerate(np.array_split(np.arange(n),n if folds is None else min(folds,n)),1):
        cutoff=eligible[part[-1]]
        bars=aggregate(m.loc[m.index<cutoff],tf)
        if bars.empty or bars.index[-1]!=cutoff: raise ValueError('Incomplete candle at '+str(cutoff))
        current=recognize(bars,method)
        if previous is not None:
            pd.testing.assert_frame_equal(previous,current.loc[:previous.index[-1]],check_exact=True,check_dtype=False,check_freq=False)
        new=current.loc[eligible[part[0]]:cutoff].copy()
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

def timing(q,labels,tf,method,grace=5):
    """Match independent events once, forward only. Distinguish incomplete follow-up."""
    if 'lifecycle_event' not in labels:return []
    sub=labels.loc[labels.tf.eq(tf)].dropna(subset=['lifecycle_event'])
    actual=pd.Series(sub.lifecycle_event.values,index=pd.to_datetime(sub.timestamp,utc=True)).sort_index()
    seen=set();records=[]
    for t,event in actual.items():
        if event=='none':continue
        i=q.index.get_loc(t)
        matches=[j for j in range(i,min(i+grace+1,len(q))) if j not in seen and q.lifecycle_event.iat[j]==event]
        j=matches[0] if matches else None
        if j is not None:seen.add(j)
        result=('on time' if i==j else 'delayed') if j is not None else ('incomplete' if i+grace>=len(q) else 'missed')
        records.append(dict(tf=tf,method=method,event=event,expected_at=t,observed_at=q.index[j] if j is not None else None,
            delay_bars=j-i if j is not None else None,result=result))
    return records
