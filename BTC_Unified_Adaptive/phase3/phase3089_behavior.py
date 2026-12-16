import numpy as np
import pandas as pd

def behavior(b,r,k,entry,stop):
    # b indexed by open time; pattern timestamps are close times.
    p=b.index.get_indexer([r.second_peak-pd.Timedelta(minutes=15)])[0]
    f=b.index.get_indexer([r.first_peak-pd.Timedelta(minutes=15)])[0]
    a=float(r.atr); c=b.iloc[k]; span=max(c.high-c.low,1e-12)
    if not 0<=f<p<=k or a<=0: return {}
    prior=b.iloc[max(0,f-20):f+1]; peak=b.iloc[p]; ps=max(peak.high-peak.low,1e-12)
    support=b.low.iloc[max(0,k-100):k].dropna(); support=support[support<entry]
    risk=stop-entry
    return dict(prior_rise_atr=r.prior_rise_atr,prior_duration_bars=r.prior_duration_bars,peak_gap_atr=r.peak_gap_atr,depth_atr=r.depth_atr,trend_efficiency=abs(prior.close.iloc[-1]-prior.close.iloc[0])/max(prior.close.diff().abs().sum(),1e-12),peak_upper_wick=(peak.high-max(peak.open,peak.close))/ps,peak_close_location=(peak.close-peak.low)/ps,bear_body_atr=(c.open-c.close)/a,close_location=(c.close-c.low)/span,neckline_displacement=(r.neckline-c.close)/a,relative_volume=c.volume/b.volume.iloc[max(0,k-20):k].mean(),support_room_r=(entry-support.max())/risk if len(support) and risk>0 else np.nan,cost_r=entry*.0014/risk if risk>0 else np.nan)

def diagnose(trades):
    if trades.empty: return pd.DataFrame(),pd.DataFrame()
    base=trades[(trades.cohort=='A_original')&(trades.rule=='baseline')].copy(); base['outcome']=np.where(base.net_r>0,'win','nonwin')
    cols=[c for c in base if c.startswith('feature_')]
    rows=[]
    for (mode,outcome),g in base.groupby(['mode','outcome']):
        for c in cols:
            v=g[c].dropna(); rows.append(dict(mode=mode,outcome=outcome,feature=c,n=len(v),median=v.median(),q25=v.quantile(.25),q75=v.quantile(.75)))
    return base,pd.DataFrame(rows)

def alternative_audit(alts,b,swings,coverage):
    rows=[]; s=swings.copy(); s.confirmed_at=pd.to_datetime(s.confirmed_at,utc=True); s.pivot_close=pd.to_datetime(s.pivot_close,utc=True)
    trend=coverage.set_index('time').trend; trend.index=pd.to_datetime(trend.index,utc=True)
    for r in alts.itertuples():
        f=b.index.get_indexer([r.first_peak-pd.Timedelta(minutes=15)])[0]; p=b.index.get_indexer([r.second_peak-pd.Timedelta(minutes=15)])[0]; k=b.index.get_indexer([r.detected_at-pd.Timedelta(minutes=15)])[0]
        if not 0<=f<p<=k: continue
        a=b.atr.iloc[f]; lows=s[(s.side=='low')&(s.confirmed_at<=r.first_peak)&(s.pivot_close<r.first_peak)&(s.pivot_close>=r.first_peak-pd.Timedelta(minutes=1500))].sort_values('pivot_close'); rise=(b.high.iloc[f]-lows.price.iloc[-1])/a if len(lows) and a>0 else np.nan
        t=trend.get(r.first_peak,'UNKNOWN'); gap=abs(b.high.iloc[f]-b.high.iloc[p])/a; depth=(min(b.high.iloc[f],b.high.iloc[p])-r.neckline)/a
        reasons=[]
        if t!='UP': reasons.append('preceding_trend_unverified')
        if not rise>=2: reasons.append('insufficient_rise')
        if not gap<=.6: reasons.append('peak_gap')
        if not depth>=1: reasons.append('valley_depth')
        if b.close.iloc[f+1:k+1].max()>r.upper+.25*a: reasons.append('invalidated_before_detection')
        rows.append(dict(review_id=r.review_id,first_peak=r.first_peak,second_peak=r.second_peak,detected_at=r.detected_at,prior_trend=t,prior_rise_atr=rise,peak_gap_atr=gap,depth_atr=depth,gate='review_required' if not reasons else 'rejected',reasons=';'.join(reasons),manual_valid=''))
    return pd.DataFrame(rows)
