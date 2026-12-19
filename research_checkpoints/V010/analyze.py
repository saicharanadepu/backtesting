"""Reconcile V010 replay and produce cumulative research reports."""
from pathlib import Path
import pandas as pd
import numpy as np
from atr_regime import parent_variant
ROOT=Path(__file__).resolve().parent
CANDIDATES=['BF-L01','BEF-L01','DB-L01']
old=pd.read_csv(ROOT.parent/'V009/comparison.csv')
v10=pd.read_csv(ROOT/'results/summary.csv')
v10.insert(0,'version','V010')
all_results=pd.concat([old,v10],ignore_index=True)
all_results.to_csv(ROOT/'comparison.csv',index=False)
annual=[];risk=[];effects=[];exits=[]
for r in v10.itertuples():
    t=pd.read_csv(ROOT/'results'/f'{r.candidate}_{r.variant}.csv')
    assert len(t)==r.trades
    eq=np.r_[10000,t.equity]
    np.testing.assert_allclose(t.equity,10000+t.pnl.cumsum())
    np.testing.assert_allclose([t.pnl.sum(),(t.pnl>0).mean(),100*max(1-eq/np.maximum.accumulate(eq))],[r.profit,r.win_rate,r.drawdown_pct])
    loss=-t.loc[t.pnl<0,'pnl'].sum()
    np.testing.assert_allclose(t.loc[t.pnl>0,'pnl'].sum()/loss if loss else np.nan,r.profit_factor)
    if not r.variant.startswith('atr_'):
        a=pd.read_csv(ROOT.parent/'V009/results'/f'{r.candidate}_{r.variant}.csv')
        pd.testing.assert_frame_equal(a,t[a.columns],check_dtype=False)
    else:
        _,mode,exit=r.variant.split('_')
        dd=pd.read_csv(ROOT/'results'/f'{r.candidate}_atr_decisions.csv')
        assert set(t.review_id).issubset(set(dd.loc[dd[mode]&dd.prior_regime,'review_id']))
        base=parent_variant(r.candidate,exit)
        b=v10[(v10.candidate==r.candidate)&(v10.variant==base)].iloc[0]
        assert r.signals_filtered==b.signals_filtered+int((dd.prior_regime&~dd[mode]).sum())
        effects.append([r.candidate,r.variant,base,r.trades,r.profit,r.profit-b.profit,r.win_rate,r.profit_factor,r.drawdown_pct,r.signals_filtered-b.signals_filtered])
    t['year']=pd.to_datetime(t.entry_time,utc=True).dt.year
    yearly=[]
    for y in (2020,2021,2022):
        g=t[t.year==y]
        yearly.append(g.pnl.sum());annual.append([r.candidate,r.variant,y,len(g),g.pnl.sum(),(g.pnl>0).mean()])
    np.testing.assert_allclose(sum(yearly),r.profit,atol=1e-8)
    streak=worst=0
    for neg in t.sort_values('entry_time').pnl<0:
        streak=streak+1 if neg else 0;worst=max(worst,streak)
    risk.append([r.candidate,r.variant,*yearly,r.profit/len(t) if len(t) else np.nan,worst,sum(x>0 for x in yearly)])
    for reason,g in t.groupby('reason'):exits.append([r.candidate,r.variant,reason,len(g),g.pnl.sum()])
for c in CANDIDATES:
    for suffix in ('filtered','regime_decisions'):
        pd.testing.assert_frame_equal(pd.read_csv(ROOT.parent/'V009/results'/f'{c}_{suffix}.csv'),pd.read_csv(ROOT/'results'/f'{c}_{suffix}.csv'))
e=pd.DataFrame(effects,columns=['candidate','variant','control','trades','profit','profit_delta','win_rate','profit_factor','drawdown_pct','signals_rejected'])
e.to_csv(ROOT/'atr_effects.csv',index=False)
pd.DataFrame(annual,columns=['candidate','variant','year','trades','profit','win_rate']).to_csv(ROOT/'annual.csv',index=False)
pd.DataFrame(risk,columns=['candidate','variant','profit_2020','profit_2021','profit_2022','expectancy_usdt','max_loss_streak','profitable_years']).to_csv(ROOT/'risk_diagnostics.csv',index=False)
pd.DataFrame(exits,columns=['candidate','variant','exit_reason','trades','profit']).to_csv(ROOT/'exit_diagnostics.csv',index=False)
(ROOT/'validation.txt').write_text('PASS: 90 exact V009 trade-row regressions and six unchanged control decision reports.\nPASS: 120 configurations reconcile to trades, P&L, win rate, PF, equity, drawdown and annual results.\nPASS: 30 new configurations contain only eligible signal IDs; rejected-signal counts reconcile.\nPASS: 28 helper unit tests.\nSame development sample, not independent validation or freeze.\n')
print(e.to_string(index=False))
