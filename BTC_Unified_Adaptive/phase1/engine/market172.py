"""Closed-bar state, isolated retrospective episode and pivot review."""
import numpy as np
import pandas as pd

def annotate(q):
    if not q.index.is_unique or not q.index.is_monotonic_increasing:
        raise ValueError("Expected sorted unique closes")
    import local174
    q=local174.annotate(q)
    t=q.trend
    d=t.where(t.isin(['bullish','bearish']),'undetermined')
    r=q.range_state
    state=np.select([r.eq('break_pending'),r.eq('independent_range_candidate'),
        r.eq('trend_pause'),t.eq('sideways')],['break_pending','range_candidate','trend_pause','sideways'],default=t.to_numpy(dtype=object))
    a=q.assign(direction172=d,state172=state,behavior172=q.movement,
        structure172=q.high_label.fillna('?')+'/'+q.low_label.fillna('?'),
        conflict172=((d=='bullish')&(q.dow=='bearish'))|((d=='bearish')&(q.dow=='bullish')))
    group=a[['direction172','state172','behavior172','local174','range174']].ne(a[['direction172','state172','behavior172','local174','range174']].shift()).any(axis=1).cumsum()
    return a.assign(episode172=group,bars172=a.groupby(group).cumcount()+1)

def review(a):
    # Snapshot levels at first observation. Never return outcomes to annotate.
    cols=['direction172','state172','behavior172','structure172','local174','range174','major_smc','authoritative_choch','mss168','close','momentum']
    ep=a.loc[a.bars172.eq(1),cols].copy()
    ep['end_seen']=a.index[a.episode172.ne(a.episode172.shift(-1))]
    ep['bars']=a.bars172[a.episode172.ne(a.episode172.shift(-1))].to_numpy()
    ep['next_state']=ep.state172.shift(-1).fillna('open')
    ep['next_behavior']=ep.behavior172.shift(-1).fillna('open')
    c=a.close.to_numpy(); rows=[]
    highs=a.major_high_price.ffill(); lows=a.major_low_price.ffill()
    for side in ['high','low']:
        origin=a['major_'+side+'_origin']; price=a['major_'+side+'_price']
        fresh=origin.notna() & price.notna() & ~pd.DataFrame(dict(o=origin,p=price)).duplicated()
        for i in np.flatnonzero(fresh):
            h=highs.iloc[i]; l=lows.iloc[i]
            guard=a.protected_level.iloc[i]
            if side=='high' and a.trend.iloc[i]=='bullish' and pd.notna(guard):l=guard
            if side=='low' and a.trend.iloc[i]=='bearish' and pd.notna(guard):h=guard
            outcome='open'; j=i+1
            if not h>l: outcome='insufficient_levels'
            elif not l<=c[i]<=h: outcome='already_outside'
            else:
                while j<len(c) and l<=c[j]<=h:j+=1
                if j<len(c):outcome='upper_break' if c[j]>h else 'lower_break'
            done=outcome.endswith('_break')
            path=c[i:(j+1 if done else len(c) if outcome=='open' else i+1)]
            depth=(h-path.min() if side=='high' else path.max()-l)/(h-l) if h>l else np.nan
            rows.append([origin.iloc[i],a.index[i],side,a[side+'_label'].iloc[i],a.trend.iloc[i],a.momentum.iloc[i],l,h,outcome,a.index[j] if done else pd.NaT,j-i if done else None,depth])
    return ep,pd.DataFrame(rows,columns='pivot observed side label trend momentum lower upper outcome resolved elapsed_bars excursion_in_spans'.split())

def export(z,a,tf,method):
    ep,piv=review(a)
    for name,df in [('episodes',ep),('pivots',piv)]:
        z.writestr(f'v172/{tf}_{method}_{name}.csv',df.to_csv(index=name=='episodes'))
