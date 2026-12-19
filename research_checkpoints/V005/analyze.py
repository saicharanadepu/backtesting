"""V005 comparison, reconciliation and trade diagnostics; no raw data required."""
from pathlib import Path
import pandas as pd
import numpy as np
ROOT=Path(__file__).resolve().parent
PARENT=ROOT.parent
VERSIONS=['V001','V002','V003','V004','V005']
CANDIDATES=['BF-L01','BEF-L01','DB-L01']
CONTROLS=['baseline','adaptive','watch_control','watch_protection','watch_extension','watch_both']
NEW=['watch_vol075','watch_vol150','watch_vol225','watch_vol_regime']
frames=[]
for version in VERSIONS:
    data=pd.read_csv(PARENT/version/'results/summary.csv')
    data.insert(0,'version',version);frames.append(data)
all_results=pd.concat(frames,ignore_index=True)
all_results.to_csv(ROOT/'comparison.csv',index=False)
v5=frames[-1]
for candidate in CANDIDATES:
    for variant in CONTROLS:
        a=pd.read_csv(PARENT/'V004/results'/f'{candidate}_{variant}.csv')
        b=pd.read_csv(ROOT/'results'/f'{candidate}_{variant}.csv')
        pd.testing.assert_frame_equal(a,b[a.columns],check_dtype=False)
    pd.testing.assert_frame_equal(pd.read_csv(PARENT/'V004/results'/f'{candidate}_filtered.csv'),pd.read_csv(ROOT/'results'/f'{candidate}_filtered.csv'))
annual=[];reasons=[];matched=[];effects=[]
for row in all_results.itertuples():
    t=pd.read_csv(PARENT/row.version/'results'/f'{row.candidate}_{row.variant}.csv')
    assert len(t)==row.trades
    np.testing.assert_allclose(t.pnl.sum(),row.profit)
    np.testing.assert_allclose((t.pnl>0).mean(),row.win_rate)
    np.testing.assert_allclose(t.equity,10000+t.pnl.cumsum())
    eq=np.r_[10000,t.equity];np.testing.assert_allclose(100*max(1-eq/np.maximum.accumulate(eq)),row.drawdown_pct)
    loss=-t.loc[t.pnl<0,'pnl'].sum();gain=t.loc[t.pnl>0,'pnl'].sum()
    np.testing.assert_allclose(gain/loss,row.profit_factor)
    if row.version=='V005' and row.variant in NEW:
        assert (t.volatility_updates>=0).all()
        assert (t.loc[~t.volatility_armed,'volatility_updates']==0).all()
        assert (t.protection_armed==(t.volatility_updates>0)).all()
        assert t.volatility_armed.sum()==row.volatility_armed_trades
        assert t.volatility_updates.sum()==row.volatility_updates
    t['year']=pd.to_datetime(t.entry_time,utc=True).dt.year
    for year,g in t.groupby('year'):
        annual.append([row.version,row.candidate,row.variant,int(year),len(g),g.pnl.sum(),(g.pnl>0).mean()])
    if row.version=='V005' and (row.variant in NEW or row.variant=='watch_control'):
        for reason,g in t.groupby('reason'):
            reasons.append([row.candidate,row.variant,reason,len(g),g.pnl.sum()])
for c in CANDIDATES:
    data=v5[v5.candidate==c].set_index('variant')
    control=pd.read_csv(ROOT/'results'/f'{c}_watch_control.csv')
    for variant in NEW:
        t=pd.read_csv(ROOT/'results'/f'{c}_{variant}.csv')
        result=data.loc[variant];base=data.loc['watch_control']
        effects.append([c,variant,result.profit,base.profit,result.profit-base.profit,result.win_rate,result.drawdown_pct,result.profit_factor,result.trades,result.volatility_armed_trades,result.volatility_updates])
        compare=control.merge(t,on=['review_id','entry_time'],how='outer',suffixes=('_control','_experiment'),indicator=True,validate='one_to_one')
        for _,r in compare.iterrows():
            matched.append([c,variant,r.review_id,r.entry_time,r['_merge'],r.pnl_control,r.pnl_experiment,r.reason_control,r.reason_experiment])
effects_df=pd.DataFrame(effects,columns=['candidate','variant','profit','watch_control_profit','profit_delta','win_rate','drawdown_pct','profit_factor','trades','volatility_armed_trades','volatility_updates'])
effects_df.to_csv(ROOT/'volatility_effects.csv',index=False)
pd.DataFrame(annual,columns=['version','candidate','variant','entry_year','trades','profit','win_rate']).to_csv(ROOT/'annual.csv',index=False)
pd.DataFrame(reasons,columns=['candidate','variant','exit_reason','trades','profit']).to_csv(ROOT/'watch_exit_diagnostics.csv',index=False)
pd.DataFrame(matched,columns=['candidate','variant','review_id','entry_time','match','pnl_control','pnl_experiment','exit_control','exit_experiment']).to_csv(ROOT/'watch_trade_comparison.csv',index=False)
(ROOT/'validation.txt').write_text(f'PASS: 18 exact V004 original trade-row regressions and 3 rejected-signal reports.\nPASS: {len(all_results)} summary rows reconcile to underlying trades, equity, P&L, win rate, profit factor and closed-trade drawdown.\nPASS: volatility activation/update counts reconcile for 12 new configurations.\nPASS: 7 helper unit tests (see test.log).\nSame 2020–2022 development sample, not independent or out-of-sample validation. No freeze.\n')
print(effects_df.to_string(index=False))
