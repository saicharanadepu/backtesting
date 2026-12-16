"""Closed candle watches. No outcome or higher-timeframe data enters detection."""
import pandas as pd
import numpy as np
from challenger140 import DIR
METHOD='E142_watch'

def watch(q):
    x=q.copy(deep=False)
    high=low=previous=np.nan
    side=0
    guard=np.nan
    opened=None
    rows=[]
    cols='micro_high_price micro_low_price close open momentum impulse_gate signed_efficiency acceleration move_units break_units trend protected_level minor_trend range_state range_event decision_event pullback_phase'.split()
    for i,r in enumerate(q[cols].itertuples()):
        d=DIR.get(r.trend,0)
        event='none';kind='none';status='none';lead=np.nan
        if side and side*(r.close-guard)<0:
            status='invalidated';side=0
        if r.decision_event!='none':
            if side==d and side:
                lead=i-opened;status='matched'
            else:status='no prior watch'
            side=0
        move=1 if previous<=high<r.close else -1 if previous>=low>r.close else 0
        anchor=low if move==1 else high
        impulse=move and move*r.momentum>r.impulse_gate and move*r.signed_efficiency>0 and move*r.acceleration>0 and move*r.move_units>=r.break_units and move*(r.close-r.open)>0
        if impulse and move!=side and move*(r.close-anchor)>0 and r.decision_event=='none':
            if side:status='replaced'
            side=move;opened=i;guard=anchor
            event='up' if side==1 else 'down'
            if r.range_event in ('break_up','break_down','outside_persisted'):kind='range expansion'
            elif r.range_state!='outside_range':kind='inside range'
            elif not d:kind='trend candidate'
            elif side!=d:
                kind='reversal risk' if DIR.get(r.minor_trend,0)==side else 'pullback risk'
            elif r.pullback_phase in ('recovery','retracement','completed'):kind='recovery'
            else:kind='continuation'
        fading=bool(d and d*r.acceleration<0 and d*r.momentum<0 and d*r.move_units<0)
        rows.append((event,kind,status,side,guard if side else np.nan,lead,fading))
        if pd.notna(r.micro_high_price):high=r.micro_high_price
        if pd.notna(r.micro_low_price):low=r.micro_low_price
        previous=r.close
    keys='watch_event watch_kind watch_status watch_side watch_guard watch_lead exhaustion_risk'.split()
    x[keys]=pd.DataFrame(rows,index=x.index,columns=keys)
    return x

def context(q):
    if 'watch_side' not in q:return q
    h=q.get('higher_trend',pd.Series(index=q.index,dtype=object)).map(DIR)
    return q.assign(watch_context=np.select([q.watch_side.eq(0),h.isna(),h.eq(q.watch_side)],['inactive','unavailable','aligned'],default='opposed'))

def report(q,tf,folds):
    """Within-fold forward outcomes. No retrospective information enters replay."""
    rows=[]
    c=q.close.to_numpy();a=q.atr.to_numpy()
    for group,col in [('C140','decision_event'),('E142','watch_event')]:
        for i in np.flatnonzero(q[col].ne('none').to_numpy()):
            d=DIR.get(q.trend.iat[i],0) if group=='C140' else (1 if q.watch_event.iat[i]=='up' else -1)
            outcome='incomplete'
            for j in range(i+1,min(len(q),i+11)):
                if folds[j]!=folds[i]:break
                delta=d*(c[j]-c[i])
                if abs(delta)>=a[i]:
                    outcome='favorable' if delta>0 else 'adverse';break
                if j==i+10:outcome='unresolved'
            rows.append(dict(tf=tf,timestamp=q.index[i],source=group,kind=q[col].iat[i] if group=='C140' else q.watch_kind.iat[i],
                outcome=outcome,fold=folds[i],higher=q.watch_context.iat[i] if group=='E142' else q.higher_context.iat[i],
                prior_watch_lead=q.watch_lead.iat[i] if group=='C140' else np.nan))
    return pd.DataFrame(rows)

def summarize(events):
    rows=[]
    for (tf,source),g in events.groupby(['tf','source']):
        v=g[g.outcome!='incomplete']
        rows.append(dict(tf=tf,source=source,total=len(g),evaluated=len(v),favorable=v.outcome.eq('favorable').sum(),
            adverse=v.outcome.eq('adverse').sum(),unresolved=v.outcome.eq('unresolved').sum(),
            favorable_pct=round(v.outcome.eq('favorable').mean()*100,2),
            prior_watches=g.prior_watch_lead.count() if source=='C140' else None,
            median_lead=g.prior_watch_lead.dropna().median() if g.prior_watch_lead.notna().any() else None))
    return pd.DataFrame(rows)
