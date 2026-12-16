"""Recognition-first gate. No trades until independent chart labels are reviewed."""
import pandas as pd
import numpy as np
from phase2_recognition import bars15
from phase1_ui import structure
from phase1_hierarchy import compute
from phase1_market import classify
from swing_review import evidence

def execute(data,start,end,progress=lambda n,t,label:None):
    b=bars15(data,int(start.timestamp()),int(end.timestamp()))
    if b.index[0]>start-pd.Timedelta(days=2): raise ValueError('At least two days of complete warmup required')
    s=structure(b,3); swings,breaks,q=compute(s); regime=classify(s,q)
    ev=evidence(s); highs=[]; lows=[]; rows=[]; active=[]
    atr=pd.concat([b.high-b.low,(b.high-b.close.shift()).abs(),(b.low-b.close.shift()).abs()],axis=1).max(axis=1).rolling(14).mean()
    by={t:list(g.itertuples()) for t,g in ev.groupby('confirmed_at')}; pos={t:i for i,t in enumerate(b.index)}
    for i,(t,c) in enumerate(b.iterrows()):
        if i%500==0: progress(i,len(b),'Trend, swings and textbook recognition')
        for r in active[:]:
            if c.close>r['upper']+.25*r['atr']:
                r['failure_at']=t; r['status']='invalidated'; active.remove(r)
            elif i-r['det_i']>50:
                r['status']='expired' if r['breakout_at'] is None else 'breakout_no_retest'; active.remove(r)
            elif r['breakout_at'] is None and c.close<r['neckline']:
                r['breakout_at']=t; r['status']='confirmed_breakdown'
            elif r['breakout_at'] is not None and t>r['breakout_at'] and c.high>=r['neckline'] and c.close<r['neckline'] and r['retest_at'] is None:
                r['retest_at']=t; r['status']='retested'; active.remove(r)
        for e in by.get(t,[]):
            p=pos[e.pivot_close]
            if e.side=='low': lows.append(p); continue
            if highs:
                x=highs[-1]; middle=[j for j in lows if x<j<p]; a=atr.iloc[x]
                if start<t<=end and np.isfinite(a) and a>0 and 6<=p-x<=100 and middle:
                    z=min(middle,key=lambda j:b.low.iloc[j]); upper=max(b.high.iloc[x],b.high.iloc[p]); neck=b.low.iloc[z]
                    prior=[j for j in lows if j<x and j>=x-100]; anchor=prior[-1] if prior else None
                    rise=(b.high.iloc[x]-b.low.iloc[anchor])/a if anchor is not None else np.nan
                    # Trend at first peak, not at second peak or after breakdown.
                    trend=s.trend.iloc[x]; ext=q.external_direction.iloc[x]; market=regime.condition.iloc[x]
                    gap=abs(b.high.iloc[x]-b.high.iloc[p])/a; depth=(min(b.high.iloc[x],b.high.iloc[p])-neck)/a
                    reasons=[]
                    if trend!='UP': reasons.append('no_confirmed_preceding_HH_HL')
                    if not np.isfinite(rise) or rise<2: reasons.append('insufficient_prior_swing')
                    if gap>.6: reasons.append('unequal_peaks')
                    if depth<1: reasons.append('shallow_valley')
                    if b.low.iloc[x+1:p].min()<neck: reasons.append('neckline_not_actual_low')
                    if b.close.iloc[x+1:i+1].max()>upper+.25*a: reasons.append('resistance_already_invalidated')
                    significance='rejected' if reasons else 'major_candidate' if ext=='UP' and rise>=4 else 'local_candidate'
                    r=dict(review_id=f'DT{len(rows)+1}',side='SELL',first_peak=b.index[x],second_peak=b.index[p],valley=b.index[z],prior_anchor=b.index[anchor] if anchor is not None else pd.NaT,detected_at=t,det_i=i,upper=upper,neckline=neck,atr=a,prior_trend=trend,external_direction=ext,prior_regime=market,prior_rise_atr=rise,prior_duration_bars=x-anchor if anchor is not None else None,peak_gap_atr=gap,depth_atr=depth,significance=significance,rejection=';'.join(reasons),status='rejected' if reasons else 'developing',breakout_at=None,retest_at=None,failure_at=None)
                    rows.append(r)
                    if not reasons:
                        if c.close<neck: r['breakout_at']=t; r['status']='confirmed_breakdown'
                        active.append(r)
            highs.append(p)
    patterns=pd.DataFrame(rows); coverage=regime.join(s[['trend']]).loc[(b.index>start)&(b.index<=end)].reset_index(names='time')
    labels=patterns.reindex(columns=['review_id','first_peak','second_peak','detected_at','significance']).assign(manual_valid='',manual_reason='')
    return dict(coverage=coverage,swings=swings,structural_breaks=breaks,patterns=patterns,manual_review=labels,candles=b.reset_index(names='time'))
