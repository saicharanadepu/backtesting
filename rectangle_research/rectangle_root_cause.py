"""Diagnostic-only price path analysis. Never used as a live entry feature."""
from pathlib import Path
import argparse
import pandas as pd
import numpy as np

def analyze(price,events,trades):
    b=pd.read_csv(price,parse_dates=['timestamp']).set_index('timestamp');b.index+=pd.Timedelta(minutes=5)
    e=pd.read_csv(events,parse_dates=['at'])
    t=pd.read_csv(trades,parse_dates=['entry_at','exit_bar_close','decision'])
    out=[]
    for r in t.itertuples():
        g=e[e.rectangle_id==r.rectangle_id].sort_values('at')
        kind='rectangle_confirmed' if r.stage=='early' and r.maturity=='developing' else 'rectangle_matured' if r.stage=='early' else 'false_breakout' if r.stage=='fakeout' else r.stage
        ev=g[g.event==kind]
        if ev.empty:continue
        q=ev.iloc[0];width=q.upper-q.lower;side=r.side;risk=abs(r.entry-r.stop)
        v=b.loc[(b.index>r.entry_at)&(b.index<r.exit_bar_close)]
        favorable=(side*(v.close-r.entry)).max()/risk if len(v) else 0
        adverse=(-side*(v.close-r.entry)).max()/risk if len(v) else 0
        mfe=max(0,favorable) if pd.notna(favorable) else 0;mae=max(0,adverse) if pd.notna(adverse) else 0
        lvl=q.upper if side==1 else q.lower
        before=b.loc[(b.index>g['at'].iloc[0])&(b.index<=r.decision)]
        cross=before[side*(before.close-lvl)>0]
        delay=(r.decision-cross.index[0]).total_seconds()/60 if r.stage=='breakout' and len(cross) else np.nan
        overshoot=side*(r.entry-lvl)/width if r.stage in ('breakout','retest') else np.nan
        target=lvl+side*width
        remaining=side*(target-r.entry)/risk if r.stage in ('breakout','retest') else np.nan
        out.append(dict(stage=r.stage,maturity=r.maturity,model=r.model,rectangle_id=r.rectangle_id,side=side,net_usdt=r.net_usdt,reason=r.reason,risk_width=risk/width,entry_overshoot_width=overshoot,remaining_measured_R=remaining,first_5m_cross_delay_minutes=delay,pre_exit_close_MFE_R=mfe,pre_exit_close_MAE_R=mae,fee_pct_nominal_risk=100*.001*r.entry/risk))
    return pd.DataFrame(out)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('price',type=Path);p.add_argument('events',type=Path);p.add_argument('trades',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    analyze(a.price,a.events,a.trades).to_csv(a.output,index=False)
