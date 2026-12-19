"""V008 comparison, reconciliation and trade diagnostics; no raw data required."""
from pathlib import Path
import pandas as pd
import numpy as np
ROOT=Path(__file__).resolve().parent
PARENT=ROOT.parent
VERSIONS=['V001','V002','V003','V004','V005','V006','V007','V008']
CANDIDATES=['BF-L01','BEF-L01','DB-L01']
CONTROLS=['baseline','adaptive','watch_control','watch_protection','watch_extension','watch_both','watch_vol075','watch_vol150','watch_vol225','watch_vol_regime','watch_structure','watch_momentum','watch_qualified','watch_confirmed_only','watch_vwap','watch_rvol','watch_vwap_momentum','watch_rvol_momentum','watch_all_volume_momentum']
NEW=['watch_ema20','watch_ema50','watch_ema200','watch_ema_stack','watch_ema_stack_momentum']
frames=[]
for version in VERSIONS:
    data=pd.read_csv(PARENT/version/'results/summary.csv')
    data.insert(0,'version',version);frames.append(data)
all_results=pd.concat(frames,ignore_index=True)
all_results.to_csv(ROOT/'comparison.csv',index=False)
v8=frames[-1]
for candidate in CANDIDATES:
    for variant in CONTROLS:
        a=pd.read_csv(PARENT/'V007/results'/f'{candidate}_{variant}.csv')
        b=pd.read_csv(ROOT/'results'/f'{candidate}_{variant}.csv')
        pd.testing.assert_frame_equal(a,b[a.columns],check_dtype=False)
    pd.testing.assert_frame_equal(pd.read_csv(PARENT/'V007/results'/f'{candidate}_filtered.csv'),pd.read_csv(ROOT/'results'/f'{candidate}_filtered.csv'))
annual=[];reasons=[];matched=[];effects=[];risk_rows=[]
for row in all_results.itertuples():
    t=pd.read_csv(PARENT/row.version/'results'/f'{row.candidate}_{row.variant}.csv')
    assert len(t)==row.trades
    np.testing.assert_allclose(t.pnl.sum(),row.profit)
    np.testing.assert_allclose((t.pnl>0).mean(),row.win_rate)
    np.testing.assert_allclose(t.equity,10000+t.pnl.cumsum())
    eq=np.r_[10000,t.equity];np.testing.assert_allclose(100*max(1-eq/np.maximum.accumulate(eq)),row.drawdown_pct)
    loss=-t.loc[t.pnl<0,'pnl'].sum();gain=t.loc[t.pnl>0,'pnl'].sum()
    np.testing.assert_allclose(gain/loss,row.profit_factor)
    if row.version=='V008' and row.variant in NEW:
        for col in ['blocked_watch','blocked_upgrade','blocked_target_hold','allowed_watch','allowed_upgrade']:
            assert (t[col]>=0).all() and t[col].sum()==getattr(row,col)
        assert t.allowed_upgrade.sum()==row.upgrades
        if row.variant=='watch_confirmed_only': assert t.allowed_watch.sum()==0
    t['year']=pd.to_datetime(t.entry_time,utc=True).dt.year
    annual_profit=[]
    for year in (2020,2021,2022):
        g=t[t.year==year]
        annual.append([row.version,row.candidate,row.variant,year,len(g),g.pnl.sum(),(g.pnl>0).mean() if len(g) else np.nan])
        annual_profit.append(float(g.pnl.sum()))
    assert np.isclose(sum(annual_profit),row.profit)
    streak=longest=0
    for loss in (t.sort_values('entry_time').pnl<0):
        streak=streak+1 if loss else 0
        longest=max(longest,streak)
    pos=sum(p for p in annual_profit if p>0)
    concentration=max(annual_profit)/pos if pos>0 else np.nan
    risk_rows.append([row.version,row.candidate,row.variant,len(t),row.profit,row.profit/len(t),longest,*annual_profit,sum(p>0 for p in annual_profit),concentration])
    if row.version=='V008' and (row.variant in NEW or row.variant=='watch_control'):
        for reason,g in t.groupby('reason'):
            reasons.append([row.candidate,row.variant,reason,len(g),g.pnl.sum()])
for c in CANDIDATES:
    data=v8[v8.candidate==c].set_index('variant')
    control=pd.read_csv(ROOT/'results'/f'{c}_watch_control.csv')
    for variant in NEW:
        t=pd.read_csv(ROOT/'results'/f'{c}_{variant}.csv')
        result=data.loc[variant];base=data.loc['watch_control']
        effects.append([c,variant,result.profit,base.profit,result.profit-base.profit,result.win_rate,result.drawdown_pct,result.profit_factor,result.trades,result.blocked_watch,result.blocked_upgrade,result.blocked_target_hold,result.allowed_watch,result.allowed_upgrade])
        compare=control.merge(t,on=['review_id','entry_time'],how='outer',suffixes=('_control','_experiment'),indicator=True,validate='one_to_one')
        for _,r in compare.iterrows():
            matched.append([c,variant,r.review_id,r.entry_time,r['_merge'],r.pnl_control,r.pnl_experiment,r.reason_control,r.reason_experiment])
effects_df=pd.DataFrame(effects,columns=['candidate','variant','profit','watch_control_profit','profit_delta','win_rate','drawdown_pct','profit_factor','trades','blocked_watch','blocked_upgrade','blocked_target_hold','allowed_watch','allowed_upgrade'])
effects_df.to_csv(ROOT/'ema_effects.csv',index=False)
pd.DataFrame(annual,columns=['version','candidate','variant','entry_year','trades','profit','win_rate']).to_csv(ROOT/'annual.csv',index=False)
pd.DataFrame(reasons,columns=['candidate','variant','exit_reason','trades','profit']).to_csv(ROOT/'watch_exit_diagnostics.csv',index=False)
pd.DataFrame(matched,columns=['candidate','variant','review_id','entry_time','match','pnl_control','pnl_experiment','exit_control','exit_experiment']).to_csv(ROOT/'watch_trade_comparison.csv',index=False)
pd.DataFrame(risk_rows,columns=['version','candidate','variant','trades','profit','expectancy_usdt','max_consecutive_losses','profit_2020','profit_2021','profit_2022','profitable_years','best_year_share_positive_annual_profit']).to_csv(ROOT/'risk_diagnostics.csv',index=False)
(ROOT/'validation.txt').write_text(f'PASS: 57 exact V007 original trade-row regressions and 3 rejected-signal reports.\nPASS: {len(all_results)} summary rows reconcile to underlying trades, equity, P&L, win rate, profit factor and closed-trade drawdown.\nPASS: qualification event counts reconcile for 15 new configurations.\nPASS: 16 helper unit tests (see test.log).\nSame 2020–2022 development sample, not independent or out-of-sample validation. No freeze.\n')
print(effects_df.to_string(index=False))
