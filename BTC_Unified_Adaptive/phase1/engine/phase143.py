from phase138 import recognize as frozen, minutes, CONFIGS, TIMEFRAMES, FIELDS, aggregate, parse, pd, np
from challenger140 import BASE, METHOD, confirm
from challenger141 import invalidate,METHOD as NEW
from challenger142 import METHOD as EARLY,watch
from quality143 import METHOD as RANKED,rank_alerts
METHODS=(RANKED,EARLY,METHOD,NEW,BASE)
def recognize(b,method):
    if method not in METHODS:raise ValueError('Unknown method')
    q=frozen(b,BASE)
    if method==RANKED:return rank_alerts(watch(confirm(q)))
    if method==EARLY:return watch(confirm(q))
    if method==NEW:return invalidate(confirm(q))
    return confirm(q) if method==METHOD else q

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
    from replay_memory import Prefix
    parts=np.array_split(np.arange(n),n if folds is None else min(folds,n))
    with Prefix() as previous:
        for j,part in enumerate(parts,1):
            cutoff=eligible[part[-1]]
            bars=aggregate(m.loc[m.index<cutoff],tf)
            if bars.empty or bars.index[-1]!=cutoff: raise ValueError('Incomplete candle at '+str(cutoff))
            current=recognize(bars,method)
            prior_count=previous.rows
            previous.check(current,j<len(parts))
            new=current.loc[eligible[part[0]]:cutoff].copy()
            if len(new)!=len(part) or not new.index.is_unique: raise ValueError('Missing or duplicate closes')
            check=dict(tf=tf,method=method,fold=j,first_close=new.index[0],cutoff=cutoff,
                       bars=len(new),previous_rows_checked=prior_count,passed=True)
            if ledger is not None:
                from ledger134 import append
                prior_rows,added=append(ledger[0],tf,method,current.loc[first:cutoff,['open','high','low','close','volume']],current.loc[first:cutoff],ledger[1]+'/'+str(m.index[0]))
                check.update(verified=prior_rows,appended=added)
            del current
            yield new,check

def replay(m,tf,method,start,end,folds=4,ledger=None):
    pieces=[]; checks=[]
    for q,check in walk(m,tf,method,start,end,folds=folds,ledger=ledger):
        pieces.append(q); checks.append(check)
    if not pieces: return None,[],None
    out=pd.concat(pieces,verify_integrity=True)
    return out,checks,out.tail(1)

