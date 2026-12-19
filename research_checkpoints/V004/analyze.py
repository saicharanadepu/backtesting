"""Compare V004 factorial replay with the saved V001–V003 checkpoints."""
from pathlib import Path
import pandas as pd
import numpy as np
import json

ROOT=Path(__file__).resolve().parent
PARENT=ROOT.parent
VERSIONS=['V001','V002','V003','V004']
CANDIDATES=['BF-L01','BEF-L01','DB-L01']
VARIANTS=['watch_control','watch_protection','watch_extension','watch_both']
metrics=['trades','profit','win_rate','profit_factor','drawdown_pct','upgrades']
frames=[]
for version in VERSIONS:
    data=pd.read_csv(PARENT/version/'results/summary.csv')
    data.insert(0,'version',version)
    frames.append(data)
all_results=pd.concat(frames,ignore_index=True)
all_results.to_csv(ROOT/'comparison.csv',index=False)
v4=frames[-1]
# Verify full original trade rows, not just rounded summaries.
for candidate in CANDIDATES:
    for earlier,prior,current in [('V002','baseline','baseline'),('V002','adaptive','adaptive'),('V002','watch','watch_control'),('V003','watch','watch_both')]:
        a=pd.read_csv(PARENT/earlier/'results'/f'{candidate}_{prior}.csv')
        b=pd.read_csv(ROOT/'results'/f'{candidate}_{current}.csv')
        pd.testing.assert_frame_equal(a,b[a.columns],check_dtype=False)
    pd.testing.assert_frame_equal(pd.read_csv(PARENT/'V002/results'/f'{candidate}_filtered.csv'),pd.read_csv(ROOT/'results'/f'{candidate}_filtered.csv'))
annual=[]; reasons=[]; matched=[]; effects=[]
for version in VERSIONS:
    for row in all_results[all_results.version==version].itertuples():
        t=pd.read_csv(PARENT/version/'results'/f'{row.candidate}_{row.variant}.csv')
        assert len(t)==row.trades
        np.testing.assert_allclose(t.pnl.sum(),row.profit)
        np.testing.assert_allclose((t.pnl>0).mean(),row.win_rate)
        np.testing.assert_allclose(t.equity,10000+t.pnl.cumsum())
        eq=np.r_[10000,t.equity]; np.testing.assert_allclose(100*max(1-eq/np.maximum.accumulate(eq)),row.drawdown_pct)
        loss=-t.loc[t.pnl<0,'pnl'].sum();gain=t.loc[t.pnl>0,'pnl'].sum()
        np.testing.assert_allclose(gain/loss,row.profit_factor)
        t['year']=pd.to_datetime(t.entry_time,utc=True).dt.year
        for year,g in t.groupby('year'):
            annual.append([version,row.candidate,row.variant,int(year),len(g),g.pnl.sum(),(g.pnl>0).mean()])
        if version=='V004' and row.variant in VARIANTS:
            for reason,g in t.groupby('reason'):
                reasons.append([row.candidate,row.variant,reason,len(g),g.pnl.sum()])
for c in CANDIDATES:
    data=v4[v4.candidate==c].set_index('variant')
    for metric in ['profit','win_rate','drawdown_pct','trades','profit_factor']:
        a,b,d,e=[data.loc[k,metric] for k in VARIANTS]
        effects.append([c,metric,a,b,d,e,b-a,d-a,e-a,e-b-d+a])
    control=pd.read_csv(ROOT/'results'/f'{c}_watch_control.csv')
    for variant in VARIANTS[1:]:
        t=pd.read_csv(ROOT/'results'/f'{c}_{variant}.csv')
        compare=control.merge(t,on=['review_id','entry_time'],how='outer',suffixes=('_control','_experiment'),indicator=True,validate='one_to_one')
        for _,r in compare.iterrows():
            matched.append([c,variant,r.review_id,r.entry_time,r['_merge'],r.pnl_control,r.pnl_experiment,r.reason_control,r.reason_experiment])
effects_df=pd.DataFrame(effects,columns=['candidate','metric','control','protection_only','extension_only','both','protection_effect','extension_effect','combined_effect','interaction'])
effects_df.to_csv(ROOT/'factorial_effects.csv',index=False)
pd.DataFrame(annual,columns=['version','candidate','variant','entry_year','trades','profit','win_rate']).to_csv(ROOT/'annual.csv',index=False)
pd.DataFrame(reasons,columns=['candidate','variant','exit_reason','trades','profit']).to_csv(ROOT/'watch_exit_diagnostics.csv',index=False)
pd.DataFrame(matched,columns=['candidate','variant','review_id','entry_time','match','pnl_control','pnl_experiment','exit_control','exit_experiment']).to_csv(ROOT/'watch_trade_comparison.csv',index=False)
(ROOT/'validation.txt').write_text('PASS: 12 exact trade-row regression comparisons: V002 baseline/adaptive/watch and V003 watch for three candidates.\nPASS: three V002 rejected-signal reports reproduced exactly.\nPASS: 45 saved/replayed summary rows reconcile to individual trades, P&L, equity, win rate, profit factor and closed-trade drawdown.\nPASS: 3 protection helper unit tests (see test.log).\nSame 2020–2022 development sample; not independent validation. Changes can alter holding time, later trade eligibility and compounding. No strategy freeze.\n')
print(effects_df[effects_df.metric=='profit'].to_string(index=False))
print(v4.to_string(index=False))
