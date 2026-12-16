from phase128 import detect,classify,lifecycle,events,annotate,annotate_mss,pd,np
from quality133 import track
def structure(b,method,swings=None):
    s=detect(b,method) if swings is None else swings
    major=classify(b,s,'major')
    q=lifecycle(b,major,s,"major").set_index('time').rename(columns={'trend':'trend','classical_trend':'dow'})
    q.index.name='timestamp'
    q["trend_origin"]=pd.to_datetime(q.trend_origin,utc=True).where(q.trend.isin(["bullish","bearish"]))
    prior=q[["trend","protected_level"]].shift(1)
    q['close']=b.close
    q['previous_protected']=q.protected_level.shift()
    for scale in ('major','minor'):
        d=major if scale=='major' else classify(b,s,scale)
        if scale=='minor':
            for col in ['trend','high_label','low_label']:
                q['minor_'+col]=d[col].to_numpy()
        ev=events(b,s,scale,d)
        ev=ev.loc[ev['mode']=='close'].copy()
        ev['scale']=scale
        q[scale+'_smc']='none'
        q[scale+'_level']=np.nan
        q[scale+'_mss']='none'
        if ev.empty:
            ev['choch_class']=''
            ev['signal']=''
        else:
            ev=annotate(b,s,ev,prior)
        for window in (10,20,40):
            log=track(b,ev,window)
            q=q.join(log.add_prefix(scale+'_track'+str(window)+'_'))
        if ev.empty: continue
        if not (ev.confirmed_at<ev.time).all(): raise AssertionError('Unconfirmed swing')
        side=ev.side.map({'high':'up','low':'down'})
        kind=ev.event.mask(ev.choch_class.eq('major_invalidation_candidate'),'CHoCH_candidate')
        ev['signal']=kind+'_'+side
        for t,g in ev.groupby('time'):
            q.at[t,scale+'_smc']='|'.join(sorted(set(g.signal)))
            if len(g)==1: q.at[t,scale+'_level']=g.level.iloc[0]
        # Keep scale-specific confirmations at their arrival time.
        ms=annotate_mss(b,ev)
        for t,g in ms.dropna(subset=['mss_bos_time']).groupby('mss_bos_time'):
            q.at[t,scale+'_mss']='|'.join(sorted(set(g.side.map({'high':'up','low':'down'}))))
    q['context']=np.select([q.trend.eq('insufficient'),q.reason.isin(['protected_break']),
        q.trend.isin(['sideways','transitional']),q.warning,
        q.minor_trend.isin(['bullish','bearish']) & q.minor_trend.ne(q.trend),q.trend.eq(q.minor_trend)],
        ['insufficient','invalidation','uncertain','weakening_candidate','pullback_candidate','aligned'],default='mixed')
    return q

