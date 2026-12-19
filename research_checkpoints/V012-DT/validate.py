"""Audit all variant rows and causal phase handoffs; no raw data is committed."""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
from replay_versions import VARIANTS,ENTRY_MODES
def validate(replay,out,shortlist=False,policy='strict'):
 s=pd.read_csv(out/'summary.csv');t=pd.read_csv(out/'trades.csv');a=pd.read_csv(out/'annual.csv')
 assert len(s)==(4 if shortlist else 200) and s.config.is_unique
 if not shortlist:assert set(s.variant)==set(VARIANTS) and set(s.entry)==set(ENTRY_MODES)
 p=pd.read_csv(replay/'selected_patterns.csv');p=p[p.pattern.eq('Double Top')].set_index('review_id')
 assert len(p)==2327 and p.index.is_unique and set(t.review_id).issubset(p.index)
 e=pd.DatetimeIndex(pd.to_datetime(t.entry_time,utc=True));date=pd.DatetimeIndex(pd.to_datetime(p.detected_at,utc=True).reindex(t.review_id));assert (date<=e).all()
 for tf in (60,240):
  st=pd.read_csv(replay/f'bars__{tf}_Q143_quality.csv',usecols=['timestamp','trend','dow']);st.index=pd.to_datetime(st.pop('timestamp'),utc=True)
  z=st.reindex(e,method='ffill',tolerance=pd.Timedelta(minutes=tf)-pd.Timedelta(seconds=1))
  if tf==60 or policy=='strict':assert z.trend.eq('bearish').all()
  else:assert (z.trend.isin(['bearish','transitional','sideways'])&z.dow.isin(['bearish','transitional','sideways'])).all()
 for r in s.itertuples():
  g=t[t.config.eq(r.config)];assert len(g)==r.trades
  eq=np.r_[10000,g.equity];loss=-g.loc[g.pnl<0,'pnl'].sum()
  np.testing.assert_allclose(g.equity,10000+g.pnl.cumsum(),atol=1e-6)
  np.testing.assert_allclose([g.pnl.sum(),(g.pnl>0).mean(),100*max(1-eq/np.maximum.accumulate(eq)),g.loc[g.pnl>0,'pnl'].sum()/loss if loss else np.nan],[r.net_usdt,r.win_rate,r.closed_drawdown_pct,r.profit_factor],atol=1e-6)
  np.testing.assert_allclose(a.loc[a.config.eq(r.config),'net_usdt'].sum(),r.net_usdt,atol=1e-6)
  assert g.upgrade_id.notna().sum()==r.upgrades
  if len(g)>1:assert (pd.to_datetime(g.entry_time,utc=True).iloc[1:].to_numpy()>pd.to_datetime(g.exit_bar,utc=True).iloc[:-1].to_numpy()).all()
 print(f'PASS: {len(s)} configurations reconcile; {len(t)} ledger entries have valid Phase 2 IDs and Phase 1 direction at entry; annual data, upgrades, non-overlap and closed-equity metrics reconcile.')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--replay',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--shortlist',action='store_true');p.add_argument('--context-policy',default='strict');a=p.parse_args();validate(a.replay,a.out,a.shortlist,a.context_policy)
