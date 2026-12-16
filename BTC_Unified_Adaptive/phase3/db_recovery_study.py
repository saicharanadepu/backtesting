import pandas as pd
from db_recovery import VARIANTS
from phase308_bottom_v3 import run_study
KEY=['experiment','geometry','lifecycle','mode','rule','exit_rule']
def run(data,start,end,progress=lambda *a:None,variants=VARIANTS):
    variants=list(dict.fromkeys(['baseline',*variants])); base=None; summaries=[]; comparisons=[]; trades=[]
    for i,v in enumerate(variants):
        if v not in VARIANTS: raise ValueError(v)
        result=run_study(data,start,end,lambda n,t,s:progress(i*135+n,len(variants)*135,v+': '+s),recovery=v)
        t=result['trades']; s=result['summary']; summaries.append(s.assign(recovery=v)); trades.append(t.assign(recovery=v))
        if base is None: base=t.copy(); baseline_summary=s.copy(); continue
        # Pattern IDs are unique within each configuration; match actual replays, not just filtered historical trades.
        k=KEY+['id']; a=base[k+['net_r','reason']].merge(t[k+['net_r','reason']],on=k,how='outer',suffixes=('_old','_new'),indicator=True,validate='one_to_one')
        a['loss_avoided']=(a.net_r_old<0)&(a._merge=='left_only'); a['loss_to_win']=(a.net_r_old<0)&(a.net_r_new>0); a['winner_missed']=(a.net_r_old>0)&(a._merge=='left_only'); a['winner_to_loss']=(a.net_r_old>0)&(a.net_r_new<0); a['new_trade']=a._merge=='right_only'; a['old_stop']=(a.net_r_old<0)&(a.reason_old=='stop'); a['old_timeout']=(a.net_r_old<0)&(a.reason_old=='timeout'); a['delta_r']=a.net_r_new.fillna(0)-a.net_r_old.fillna(0)
        comparisons.append(a.groupby(KEY,dropna=False)[['loss_avoided','loss_to_win','winner_missed','winner_to_loss','new_trade','old_stop','old_timeout','delta_r']].sum().reset_index().assign(recovery=v))
    summary=pd.concat(summaries,ignore_index=True); summary=summary.merge(baseline_summary[KEY+['net_r','drawdown_r','trades']].rename(columns={'net_r':'baseline_r','drawdown_r':'baseline_drawdown','trades':'baseline_trades'}),on=KEY,validate='many_to_one'); summary['delta_r']=summary.net_r-summary.baseline_r; summary['candidate']= (summary.recovery!='baseline')&(summary.delta_r>0)&(summary.net_r>0)&(summary.drawdown_r<=summary.baseline_drawdown)&(summary.trades>=30)
    return {'summary':summary,'trade_comparison':pd.concat(comparisons,ignore_index=True) if comparisons else pd.DataFrame(),'trades':pd.concat(trades,ignore_index=True),'frozen_candidates':result['frozen_candidates']}
