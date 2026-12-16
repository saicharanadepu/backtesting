"""Frozen parent replay and independent additive confirmation tests."""
from pathlib import Path
import pandas as pd
from phase308_bottom_v3 import run_study
KEY=['experiment','geometry','lifecycle','mode','rule','exit_rule']
ADDITIONS=('displacement','htf_context','acceleration','relative_volume','sweep_reclaim','break_strength','engulfing','atr_expansion')
def run(data,start,end,progress=lambda *a:None, additions=ADDITIONS):
    parents=pd.read_csv(Path(__file__).with_name('db3086_parents.csv'))
    jobs=[(parent,add,group) for parent,group in parents.groupby('recovery') for add in ('baseline',*dict.fromkeys(additions)) if add!=parent or add=='baseline']
    summaries=[]; trades=[]; comparisons=[]; baselines={}; offset=0; total=sum(len(g) for _,_,g in jobs)
    for parent,add,g in jobs:
        variant=parent if add=='baseline' else parent+'+'+add
        out=run_study(data,start,end,lambda n,t,msg:progress(offset+n,total,variant+': '+msg),recovery=variant,inventory=g)
        s=out['summary'].assign(parent=parent,addition=add); t=out['trades'].assign(parent=parent,addition=add); summaries.append(s); trades.append(t)
        k=KEY+['id']
        if add=='baseline': baselines[parent]=t[k+['net_r','reason']].copy()
        else:
            a=baselines[parent].merge(t[k+['net_r','reason']],on=k,how='outer',suffixes=('_old','_new'),indicator=True,validate='one_to_one')
            a['loss_avoided']=(a.net_r_old<0)&(a._merge=='left_only'); a['loss_to_win']=(a.net_r_old<0)&(a.net_r_new>0); a['winner_missed']=(a.net_r_old>0)&(a._merge=='left_only'); a['winner_to_loss']=(a.net_r_old>0)&(a.net_r_new<0); a['delta_r']=a.net_r_new.fillna(0)-a.net_r_old.fillna(0)
            comparisons.append(a.groupby(KEY)[['loss_avoided','loss_to_win','winner_missed','winner_to_loss','delta_r']].sum().reset_index().assign(parent=parent,addition=add))
        offset+=len(g)
    s=pd.concat(summaries,ignore_index=True); b=s[s.addition=='baseline'][KEY+['net_r','drawdown_r','trades']].rename(columns={'net_r':'parent_r','drawdown_r':'parent_dd','trades':'parent_trades'}); s=s.merge(b,on=KEY,validate='many_to_one'); s['delta_r']=s.net_r-s.parent_r; s['candidate']=(s.addition!='baseline')&(s.delta_r>0)&(s.net_r>0)&(s.drawdown_r<=s.parent_dd)&(s.trades>=30)
    t=pd.concat(trades,ignore_index=True); losses=t[t.net_r<0].groupby(KEY+['parent','addition','reason']).net_r.agg(['count','sum']).reset_index()
    return dict(summary=s,trades=t,trade_comparison=pd.concat(comparisons,ignore_index=True) if comparisons else pd.DataFrame(),remaining_losses=losses,parents=parents)
