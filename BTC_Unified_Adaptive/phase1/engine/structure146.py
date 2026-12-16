"""Closed-candle consistency checks. These do not measure recognition accuracy."""
import numpy as np
import pandas as pd
import io,zipfile,json
from timeframe135 import parse
D={'bullish':1,'bearish':-1}

def inspect(q,tf,method):
    if not len(q) or not q.index.is_unique or not q.index.is_monotonic_increasing:
        raise ValueError('Expected ordered unique close times')
    t=q.index.to_series()
    h,l=q.high_label,q.low_label
    dow=np.select([h.isna()|l.isna(),h.eq('HH')&l.eq('HL'),h.eq('LH')&l.eq('LL'),h.eq('EQUAL')|l.eq('EQUAL')],
        ['insufficient','bullish','bearish','sideways'],default='transitional')
    d=q.trend.map(D).fillna(0)
    prev=d.shift().fillna(0)
    protected=q.protected_level
    old=protected.shift()
    crossed=(q.close-old)*prev<0
    broken=q.reason.eq('protected_break')
    same=d.eq(prev)&d.ne(0)
    started=d.ne(0)&d.ne(prev)&t.ne(t.iloc[0])
    checks=[];fails=[];messages=pd.Series('',index=q.index)
    def rule(name,eligible,bad):
        eligible=eligible.fillna(False)
        flag=eligible & bad.fillna(True)
        checks.append(dict(tf=tf,method=method,rule=name,checked=int(eligible.sum()),violations=int(flag.sum())))
        if flag.any():
            f=q.loc[flag,['close','trend','dow','reason','protected_level','major_smc']].copy()
            f['prior_level']=old[flag]
            f['rule']=name
            fails.append(f)
            messages.loc[flag]+=name+' | '
    allrows=t.notna()
    rule('Dow sequence',allrows,q.dow.ne(dow))
    rule('protected level missing',d.ne(0),~np.isfinite(protected))
    rule('close beyond protected level',d.ne(0),(q.close-protected)*d<0)
    rule('protected level loosened',same,(protected-old)*d<0)
    rule('missed protected break',crossed,~broken|d.ne(0))
    rule('unsupported protected break',broken&t.ne(t.iloc[0]),~crossed)
    rule('trend start without Dow agreement',started,q.trend.ne(q.dow))
    rule('trend start without confirmed pivot',started,q.major_high_price.isna()&q.major_low_price.isna())
    rule('direct flip',prev.ne(0),d.eq(-prev))
    for side in ['high','low']:
        price=q['major_'+side+'_price']
        origin=pd.to_datetime(q[side+'_origin'],utc=True)
        observed=price.notna()
        rule(side+' origin not earlier',observed,origin.isna()|origin.ge(t))
        rule(side+' wick mismatch',observed&origin.ge(t.iloc[0]),~pd.Series(np.isclose(price,origin.map(q[side]),rtol=1e-10,atol=1e-10),index=q.index))
        prior=q['last_'+side].shift()
        diff=price-prior
        expected=np.where(diff.abs()<=price.abs()*.0001,'EQUAL',np.where(diff>0,'HH' if side=='high' else 'HL','LH' if side=='high' else 'LL'))
        rule(side+' classification mismatch',observed&prior.notna(),q[side+'_label'].ne(expected))
    for suffix,sign in [('up',1),('down',-1)]:
        bos=q.major_smc.str.contains('BOS_'+suffix,regex=False,na=False)
        # Major BOS is evaluated by structure138 against the preceding authoritative trend.
        # The prior Dow sequence is independently informative, but must not be used
        # to mark a valid authoritative-trend BOS as a structural violation.
        rule('BOS '+suffix+' without prior authoritative direction',bos&t.ne(t.iloc[0]),q.trend.shift().map(D).ne(sign))
        ch=q.major_smc.str.contains('CHoCH_candidate_'+suffix,regex=False,na=False)
        rule('CHoCH '+suffix+' without prior protected break',ch&t.ne(t.iloc[0]),~crossed|prev.ne(-sign))
    wick=((prev>0)&(q.low<old)|(prev<0)&(q.high>old))&~crossed
    conflict=d.ne(0)&q.trend.ne(q.dow)
    q=q.assign(structure_issue=messages.str.rstrip(' |'),wick_reclaim=wick,dow_disagreement=conflict)
    useful=started|broken|wick|messages.ne('')|q.trend.ne(q.trend.shift())|q.major_smc.str.contains('BOS|CHoCH',na=False)
    events=q.loc[useful,['open','high','low','close','trend','dow','high_label','low_label','reason','major_smc','protected_level','wick_reclaim','structure_issue']].copy()
    events['prior_trend']=q.trend.shift().loc[useful]
    events['previous_level']=old.loc[useful]
    ids=q.trend.ne(q.trend.shift()).cumsum()
    spans=q.assign(timestamp_utc=t).groupby(ids,sort=False).agg(state=('trend','first'),first_close=('timestamp_utc','first'),last_close=('timestamp_utc','last'),bars=('close','size'),dow_disagreement_bars=('dow_disagreement','sum'),wick_reclaims=('wick_reclaim','sum')).reset_index(drop=True)
    spans['complete']=~spans.index.isin([0,len(spans)-1])
    overview=dict(tf=tf,method=method,bars=len(q),starts=int(started.sum()),breaks=int(broken.sum()),wick_reclaims=int(wick.sum()),directional_bars=int(d.ne(0).sum()),dow_disagreement_bars=int(conflict.sum()),flagged_closes=int(messages.ne('').sum()),violations=sum(v['violations'] for v in checks))
    def detail(x):return x.rename_axis('timestamp').reset_index().assign(tf=tf,method=method)
    tables=dict(structure_summary=pd.DataFrame([overview]),structure_rules=pd.DataFrame(checks),
        structure_changes=detail(events),trend_spans=spans.assign(tf=tf,method=method))
    if fails:tables['structure_issues']=detail(pd.concat(fails).sort_index())
    return q,tables

def combine(parts):
    return {k:pd.concat([p[k] for p in parts if k in p],ignore_index=True) for k in sorted(set().union(*(p.keys() for p in parts)))}

def saved(source):
    parts=[]
    with zipfile.ZipFile(source) as z:
        for n in z.namelist():
            if not n.startswith('bars/') or not n.endswith('.csv'):continue
            tf,m=n[5:-4].split('_',1)
            with z.open(n) as f:q=pd.read_csv(f,index_col='timestamp',parse_dates=True,low_memory=False)
            if 'major_high_price' not in q:continue
            parts.append(inspect(q,parse(tf),m)[1])
    if not parts:raise ValueError('Select a Phase 1 report with adaptive swing records.')
    return combine(parts)

def archive(tables):
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
        for k,v in tables.items():z.writestr(k+'.csv',v.to_csv(index=False))
    return buf.getvalue()
if __name__=='__main__':
    import sys
    from pathlib import Path
    for name in sys.argv[1:]:
        r=saved(name);print(r['structure_summary'].to_string(index=False))
        print(r['structure_rules'].query('violations>0').to_string(index=False)[:800])
        Path('Audit146_'+Path(name).stem+'.zip').write_bytes(archive(r))
