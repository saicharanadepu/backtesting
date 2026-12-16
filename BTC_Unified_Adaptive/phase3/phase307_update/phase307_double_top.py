"""Exact frozen research replay adapter for Phase 3.07 portfolio schema."""
import pandas as pd
from phase30815 import run

def adapt(rec):
    a=rec['profit_exit_trades']; a=a[(a.cohort=='A_original')&(a['mode']=='retest')&(a.rule=='momentum')&(a.min_net_r==0)].copy()
    b=rec['trades']; b=b[(b.cohort=='A_original')&(b['mode']=='retest')&(b.rule=='baseline')&(~b.reentry.astype(bool))].copy()
    for x in (a,b): x['entry_time']=pd.to_datetime(x.entry_time,utc=True)
    t=a.merge(b,on=['review_id','entry_time'],validate='one_to_one',suffixes=('','_base'))
    if len(t)!=len(a): raise ValueError('Frozen trade join incomplete')
    out=pd.DataFrame(dict(review_id='frozen_DT_'+t.review_id,side=-1,entry_time=t.entry_time,exit_minute=pd.to_datetime(t.exit_time,utc=True),entry=t.entry,stop=t.stop,target=t.target,qty=1.,pnl=t.net_r*(t.stop-t.entry),reason=t.reason,pattern='Double Top',config='frozen_double_top_30815',context='frozen',direction='SELL',regime='unclassified'))
    out['exit_bar']=out.exit_minute.dt.floor('15min'); out['exit']=(out.entry*(1-.0005)-out.pnl)/(1+.0005)
    return out

def execute(data,start,end,folder,progress):
    return adapt(run(data,start,end,folder,progress))
