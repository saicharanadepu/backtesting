import pandas as pd
import numpy as np

def recover(audited, alternatives, b, swings, coverage, start, end):
    s=swings.copy()
    for c in ('confirmed_at','pivot_close'): s[c]=pd.to_datetime(s[c],utc=True)
    context=coverage.set_index('time'); context.index=pd.to_datetime(context.index,utc=True)
    rows=[]; accepted=[]; known=set(zip(audited.first_peak,audited.second_peak))
    for r in alternatives.itertuples():
        f,p,k=b.index.get_indexer([r.first_peak-pd.Timedelta(minutes=15),r.second_peak-pd.Timedelta(minutes=15),r.detected_at-pd.Timedelta(minutes=15)])
        reasons=[]
        if not 0<=f<p<=k or not start<=r.detected_at<end:
            rows.append(dict(review_id=r.review_id,gate='rejected',reasons='outside_coverage')); continue
        atr=b.atr.iloc[f]; q=s[(s.side=='low')&(s.confirmed_at<=r.first_peak)&(s.pivot_close<r.first_peak)&(s.pivot_close>=r.first_peak-pd.Timedelta(minutes=1500))].sort_values('pivot_close')
        rise=(b.high.iloc[f]-q.price.iloc[-1])/atr if len(q) and atr>0 else np.nan
        gap=abs(b.high.iloc[f]-b.high.iloc[p])/atr; depth=(min(b.high.iloc[f],b.high.iloc[p])-r.neckline)/atr
        trend=context.trend.get(r.first_peak,'UNKNOWN')
        if trend!='UP': reasons.append('preceding_trend')
        if not rise>=2: reasons.append('prior_rise')
        if not gap<=.6: reasons.append('peak_gap')
        if not depth>=1: reasons.append('valley_depth')
        if not np.isclose(b.low.iloc[f+1:p].min(),r.neckline): reasons.append('neckline')
        if b.close.iloc[f+1:k+1].max()>r.upper+.25*atr: reasons.append('prior_invalidation')
        if (r.first_peak,r.second_peak) in known: reasons.append('duplicate_pair')
        rows.append(dict(review_id=r.review_id,gate='rejected' if reasons else 'experimental_eligible',reasons=';'.join(reasons),prior_rise_atr=rise,depth_atr=depth,peak_gap_atr=gap))
        if reasons: continue
        known.add((r.first_peak,r.second_peak)); br=rt=fail=pd.NaT
        for j in range(k,min(k+51,len(b))):
            c=b.iloc[j]; t=b.index[j]+pd.Timedelta(minutes=15)
            if t>=end: break
            if c.close>r.upper+.25*atr: fail=t; break
            if pd.isna(br) and c.close<r.neckline: br=t
            elif pd.notna(br) and t>br and pd.isna(rt) and c.high>=r.neckline and c.close<r.neckline: rt=t
        accepted.append(dict(review_id=r.review_id,first_peak=r.first_peak,second_peak=r.second_peak,detected_at=r.detected_at,upper=r.upper,neckline=r.neckline,atr=atr,prior_rise_atr=rise,prior_duration_bars=(r.first_peak-q.pivot_close.iloc[-1]).total_seconds()/900,peak_gap_atr=gap,depth_atr=depth,refined_significance='alternative_experimental',breakout_at=br,retest_at=rt,failure_at=fail,breakdown_seen=pd.notna(br),retest_seen=pd.notna(rt)))
    return pd.DataFrame(rows),pd.DataFrame(accepted)
