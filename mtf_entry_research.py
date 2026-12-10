import numpy as np
import pandas as pd
from local_geometry_entries import simulate_entries,swing_structure_context

def context(frame,step,seconds):
    d=frame.assign(bucket=frame.timestamp//seconds*seconds)
    g=d.groupby('bucket').agg(open=('open','first'),high=('high','max'),low=('low','min'),close=('close','last'),count=('timestamp','size')).reset_index().rename(columns={'bucket':'timestamp'})
    g=g[g['count']==seconds//step].reset_index(drop=True)
    s=swing_structure_context(g).reset_index(drop=True)
    s['available']=g.timestamp+seconds
    for side in (1,-1):
        level=g.low.shift().rolling(10).min() if side==1 else g.high.shift().rolling(10).max()
        extreme=g.low if side==1 else g.high
        s['sweep_'+str(side)]=((side*(extreme-level)<0)&(side*(g.close-level)>0)).rolling(3,min_periods=1).max().astype(bool)
    s['recent_event']=s.structure_event.replace('NONE',np.nan).ffill(limit=3).fillna('NONE')
    return s

def candles(frame):
    o,h,l,c=[frame[k] for k in ('open','high','low','close')]
    span=(h-l).replace(0,np.nan); body=(c-o).abs()
    out=pd.DataFrame({'signal_at':frame.timestamp})
    for side in (1,-1):
        direction=side*(c-o)>0
        engulf=direction&(side*(c.shift()-o.shift())<0)&(np.minimum(o,c)<=np.minimum(o.shift(),c.shift()))&(np.maximum(o,c)>=np.maximum(o.shift(),c.shift()))
        wick=np.minimum(o,c)-l if side==1 else h-np.maximum(o,c)
        opposite=h-np.maximum(o,c) if side==1 else np.minimum(o,c)-l
        pin=direction&(wick>=2*body)&(wick>=.5*span)&(opposite<=.25*span)
        star=direction&(side*(c.shift(2)-o.shift(2))<0)&(body.shift()<.35*span.shift())&(side*(c-(o.shift(2)+c.shift(2))/2)>0)
        impulse=direction&(body>=.7*span)&(side*(c-c.shift())>0)
        out['candle_'+str(side)]=np.select([engulf,pin,star,impulse],['Engulfing','Rejection wick','Star','Displacement body'],default='NONE')
    return out

def stats(g):
    closed=g[g.status.ne('CENSORED')&g.net_r.notna()]
    x=closed.net_r; n=len(x); w=int((x>0).sum()); l=int((x<0).sum())
    gain=x.clip(lower=0).sum(); loss=-x.clip(upper=0).sum()
    eq=closed.groupby('exit_at').net_r.sum().sort_index().cumsum()
    return dict(trades=len(g),closed=n,wins=w,losses=l,flat=n-w-l,win_pct=100*w/n if n else np.nan,loss_pct=100*l/n if n else np.nan,net_r=x.sum(),profit_factor=gain/loss if loss else (np.inf if gain else np.nan),drawdown_r=(eq.cummax().clip(lower=0)-eq).max() if len(eq) else 0)

def run(frame,found,step,start,end,tf,report_dir,check_cancel):
    import streamlit as st
    from pathlib import Path
    if step!=900: return
    check_cancel()
    st.subheader('15M entry confirmation · 1H / 4H')
    base=simulate_entries(frame,found)
    base=base[(base.signal_at>=start)&(base.entry_at<end)].copy()
    if base.empty:
        st.info('No eligible entry events')
        return
    base=base.merge(candles(frame),on='signal_at',how='left')
    base['known_at']=base.signal_at+step
    for seconds,label in ((3600,'h1'),(14400,'h4')):
        check_cancel()
        ctx=context(frame,step,seconds).add_prefix(label+'_')
        base=pd.merge_asof(base.sort_values('known_at'),ctx.sort_values(label+'_available'),left_on='known_at',right_on=label+'_available',direction='backward')
    base['candle']=np.where(base.side.eq(1),base['candle_1'],base['candle_-1'])
    candle=base.candle.ne('NONE')&base.candle.notna()
    desired=np.where(base.side.eq(1),'BULL','BEAR')
    a=base.h1_swing_structure.eq(desired); b=base.h4_swing_structure.eq(desired)
    event=base.h1_recent_event.fillna('NONE')
    shift=np.where(base.side.eq(1),event.isin(['BULL_CHOCH','BULL_BOS','UP_BREAK']),event.isin(['BEAR_CHOCH','BEAR_BOS','DOWN_BREAK']))
    sweep=np.where(base.side.eq(1),base['h1_sweep_1'].eq(True),base['h1_sweep_-1'].eq(True))
    reversal=base.pattern.str.contains('Reversal|Rejection|Fakeout|Trap|Double|Triple|Shoulders|Wedge|Rounded|Diamond|Equal',case=False,regex=True)
    known=base.h4_swing_structure.isin(['BULL','BEAR','MIXED'])
    adaptive=(b&(a|shift|sweep))|(reversal&known&shift&sweep)
    base['pattern_type']=np.where(reversal,'REVERSAL','CONTINUATION_OR_NEUTRAL')
    base['adaptive_context']=adaptive
    variants={'Baseline':np.ones(len(base),dtype=bool),'Candle only':candle,'1H + candle':a&candle,'4H + candle':b&candle,'1H + 4H + candle':a&b&candle,'Adaptive HTF + candle':adaptive&candle}
    rows=[]
    for name,mask in variants.items():
        check_cancel()
        for key,g in base.groupby(['pattern','method','side']):
            q=g.loc[np.asarray(mask)[base.index.get_indexer(g.index)]]
            rows.append(dict(version=name,pattern=key[0],method=key[1],side=key[2],blocked=len(g)-len(q),**stats(q)))
    report=pd.DataFrame(rows)
    path=Path(report_dir); path.mkdir(parents=True,exist_ok=True)
    report.to_csv(path/f'mtf_confirmation_comparison_{tf}.csv',index=False)
    base.to_csv(path/f'mtf_confirmation_evidence_{tf}.csv',index=False)
    st.caption('Independent entry events, not portfolio returns. Original stop and target unchanged; confirmation at original signal close.')
    st.dataframe(report,hide_index=True)
    st.download_button('Download MTF comparison',report.to_csv(index=False),'mtf_confirmation_comparison.csv',key='mtf_comparison_'+tf)
