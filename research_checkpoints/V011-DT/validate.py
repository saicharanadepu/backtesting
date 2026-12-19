"""Reconcile output reports and check existing baseline parity, using private replay."""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
from replay_double_top import supertrend, align

def validate(replay,out):
    s=pd.read_csv(out/'summary.csv');t=pd.read_csv(out/'trades.csv');a=pd.read_csv(out/'annual.csv')
    assert len(s)==90 and s.config.nunique()==90
    for r in s.itertuples():
        g=t[t.config.eq(r.config)];assert len(g)==r.trades
        assert r.qualified==r.trades+r.skips
        eq=np.r_[10000, g.equity]
        np.testing.assert_allclose(g.equity,10000+g.pnl.cumsum(),atol=1e-6)
        loss=-g.loc[g.pnl<0,'pnl'].sum()
        np.testing.assert_allclose([g.pnl.sum(),(g.pnl>0).mean(),100*max(1-eq/np.maximum.accumulate(eq)),g.loc[g.pnl>0,'pnl'].sum()/loss if loss else np.nan],[r.net_usdt,r.win_rate,r.closed_drawdown_pct,r.profit_factor],atol=1e-6)
        np.testing.assert_allclose(a.loc[a.config.eq(r.config),'net_usdt'].sum(),r.net_usdt,atol=1e-6)
        assert (pd.to_datetime(g.exit_bar,utc=True)>=pd.to_datetime(g.entry_time,utc=True)).all()
        assert ((pd.to_datetime(g.exit_bar,utc=True)-pd.to_datetime(g.entry_time,utc=True)).dt.total_seconds()<=149*300).all()
        if len(g)>1:assert (pd.to_datetime(g.entry_time,utc=True).iloc[1:].to_numpy()>pd.to_datetime(g.exit_bar,utc=True).iloc[:-1].to_numpy()).all()
    for variant,original in [('breakdown','double_top_breakdown_trades.csv'),('retest','double_top_trades.csv'),('displacement','double_top_displacement_trades.csv')]:
        g=t[t.config.eq(variant+'__none__fixed_2r')].reset_index(drop=True);b=pd.read_csv(replay/original)
        assert g.review_id.tolist()==b.review_id.tolist()
        for col in ['entry_time','exit_bar']:assert pd.to_datetime(g[col],utc=True).equals(pd.to_datetime(b[col],utc=True))
        np.testing.assert_allclose(g[['entry','stop','exit','pnl','equity']],b[['entry','stop','exit','pnl','equity']],atol=1e-6)
    c=pd.read_csv(replay/'price15.csv',nrows=500);c.index=pd.to_datetime(c.pop('utc_close'),utc=True);st=supertrend(c)
    for n in (50,100,250,400):pd.testing.assert_series_equal(st.iloc[:n],supertrend(c.iloc[:n]))
    assert align(c.close,c.index[:10]+pd.Timedelta(minutes=5),15).tolist()==c.close.iloc[:10].tolist()
    # All Phase 3 entries refer to a preserved Phase 2 Double Top ID, and both
    # Phase 1 timeframes were bearish using completed snapshots at entry.
    p=pd.read_csv(replay/'selected_patterns.csv');p=p[p.pattern.eq('Double Top')].set_index('review_id')
    assert p.index.is_unique and len(p)==2327 and (p.upper>p.lower).all()
    dates=pd.to_datetime(p.detected_at,utc=True)
    assert set(t.review_id).issubset(p.index)
    ent=pd.DatetimeIndex(pd.to_datetime(t.entry_time,utc=True))
    assert (ent>=pd.DatetimeIndex(dates.reindex(t.review_id))).all()
    for tf in (15,60,240):
        st=pd.read_csv(replay/f'bars__{tf}_Q143_quality.csv',usecols=['timestamp','trend']);st.index=pd.to_datetime(st.pop('timestamp'),utc=True)
        labeled=pd.to_datetime(p[f'timestamp{tf}'],utc=True)
        assert (labeled<=dates).all()
        assert st.trend.reindex(pd.DatetimeIndex(labeled)).tolist()==p[f'trend{tf}'].tolist()
        if tf in (60,240):assert align(st.trend,ent,tf).eq('bearish').all()
    print(f'PASS: Phase 1 snapshots reconcile for {len(p)} Phase 2 Double Tops (15m/1h/4h); all {len(t)} Phase 3 ledger rows are causal IDs and bearish 1h/4h at entry.')
    print('PASS: 90 ledger reconciliations; 3 exact original baseline trade regressions; 4 Supertrend prefix checks; timestamp join and non-overlap checks.')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--replay',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();validate(a.replay,a.out)
