"""Frozen 3.08.15 original retest only; no optimization or report dependency."""
import pandas as pd
import numpy as np
from phase30815_profit import replay as profit_replay

def adapt(rec):
    a=rec['profit_exit_trades']; a=a[(a.cohort=='A_original')&(a['mode']=='retest')&(a.rule=='momentum')&(a.min_net_r==0)].copy()
    b=rec['trades']; b=b[(b.cohort=='A_original')&(b['mode']=='retest')&(b.rule=='baseline')&(~b.reentry.astype(bool))].copy()
    for x in (a,b): x['entry_time']=pd.to_datetime(x.entry_time,utc=True)
    t=a.merge(b,on=['review_id','entry_time'],validate='one_to_one',suffixes=('','_base'))
    if len(t)!=len(a): raise ValueError('Frozen trade join incomplete')
    out=pd.DataFrame(dict(review_id='frozen_DT_'+t.review_id,side=-1,entry_time=t.entry_time,exit_minute=pd.to_datetime(t.exit_time,utc=True),entry=t.entry,stop=t.stop,target=t.target,qty=1.,pnl=t.net_r*(t.stop-t.entry),reason=t.reason,pattern='Double Top',config='frozen_double_top_30815',context='frozen',direction='SELL',regime='unclassified',net_r=t.net_r))
    out['exit_bar']=out.exit_minute.dt.floor('15min'); out['exit']=(out.entry*(1-.0005)-out.pnl)/(1+.0005)
    return out

def execute(data,start,end,folder,progress):
    from phase3085 import execute as recognize
    from phase305 import signals
    from phase3069_replay import replay
    rec=recognize(data,start,end,progress)
    b=rec['candles'].set_index('time'); b.index=pd.DatetimeIndex(pd.to_datetime(b.index,utc=True)).as_unit('ns')-pd.Timedelta(minutes=15)
    m=data[['timestamp','open','high','low','close','volume']].copy(); m.index=pd.DatetimeIndex(pd.to_datetime(m.pop('timestamp'),unit='s',utc=True)).as_unit('ns'); m=m.sort_index()
    if not m.index.is_unique: raise ValueError('Duplicate source candles')
    b['volume']=m.volume.resample('15min').sum().reindex(b.index)
    b['atr']=pd.concat([b.high-b.low,(b.high-b.close.shift()).abs(),(b.low-b.close.shift()).abs()],axis=1).max(axis=1).rolling(14).mean(); x=signals(b)
    p=rec['patterns']; p=p[p.significance!='rejected'].copy(); p['retest_at']=pd.to_datetime(p.retest_at,utc=True); p['failure_at']=pd.to_datetime(p.failure_at,utc=True)
    rows=[]; last=None; entered=set()
    for r in p.sort_values(['retest_at','review_id']).itertuples():
        t=r.retest_at
        if pd.isna(t) or t<start or t>=end or (pd.notna(r.failure_at) and r.failure_at<=t) or (last is not None and t<=last) or r.review_id in entered: continue
        j=b.index.get_indexer([t])[0]
        if j<1 or t not in m.index: continue
        entry=float(m.loc[t,'open'])*.9998; stop=r.upper+.25*r.atr; dist=stop-entry; target=entry-2*dist
        if not np.isfinite(dist) or dist<=0 or target<=0: continue
        finish=min(j+49,len(b)-1,b.index.searchsorted(end)-1)
        path=m.iloc[m.index.searchsorted(t):m.index.searchsorted(b.index[finish]+pd.Timedelta(minutes=15))]
        if not path.index.equals(pd.date_range(t,periods=(finish-j+1)*15,freq='min').as_unit('ns')): continue
        out=replay(m,b,x,j,finish,entry,stop,target,-1,'fixed',.0005,.0002,trail='none'); last=out['exit_minute']; entered.add(r.review_id)
        rows.append(dict(cohort='A_original',mode='retest',rule='baseline',side='SELL',reentry=False,review_id=r.review_id,entry_time=t,entry=entry,stop=stop,target=target,net_r=out['net_per_unit']/dist,**out))
    if not rows:
        return pd.DataFrame(columns=['review_id','side','entry_time','exit_minute','entry','stop','target','qty','pnl','reason','pattern','config','context','direction','regime','net_r','exit_bar','exit'])
    rec['trades']=pd.DataFrame(rows); return adapt(profit_replay(rec,data))
