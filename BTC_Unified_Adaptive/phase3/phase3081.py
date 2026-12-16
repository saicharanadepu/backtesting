"""Causal Double Top diagnostic; no changes to trading rules."""
import ast, zipfile, json
import pandas as pd
import numpy as np
from phase2_recognition import bars15

def execute(data, baseline, recognition, progress=lambda n,t:None):
    with zipfile.ZipFile(baseline) as z:
        t=pd.read_csv(z.open('trades.csv')); k=pd.read_csv(z.open('signal_skips.csv')); meta=json.loads(z.read('metadata.json'))
    start,end=map(pd.Timestamp,meta['settings'][1:3]); b=bars15(data,int(start.timestamp()),int(end.timestamp()))
    vol=data[['timestamp','volume']].copy(); vol.index=pd.to_datetime(vol.pop('timestamp'),unit='s',utc=True); b['volume']=vol.volume.resample('15min',closed='left',label='right').sum().reindex(b.index)
    atr=pd.concat([b.high-b.low,(b.high-b.close.shift()).abs(),(b.low-b.close.shift()).abs()],axis=1).max(axis=1).rolling(14).mean()
    with zipfile.ZipFile(recognition) as z: c=pd.read_csv(z.open('candidates.csv'))
    c['review_id']='legacy_'+c.index.astype(str); c=c[c.pattern.eq('Double Top')]
    t=t[t.scope.eq('Double Top') & t.portfolio.eq('balanced')].copy(); k=k[k.pattern.eq('Double Top')].copy()
    assert len(t)==52 and abs(t.fixed_100_pnl.sum()+302.39)<.02, 'Unexpected frozen baseline'
    rows=[]; evidence=[]
    for i,r in enumerate(c.itertuples(),1):
        d=dict(review_id=r.review_id,detected_at=r.detected_at,status='UNVERIFIED')
        try:
            a,m,z=pd.to_datetime(ast.literal_eval(r.swing_timestamps),unit='s',utc=True); det=pd.Timestamp(r.detected_at)
            assert a<m<z<=det and det in b.index and all(x in b.index for x in (a,m,z))
            ia,im,iz,idet=map(b.index.get_loc,(a,m,z,det)); scale=atr.loc[det]; assert np.isfinite(scale) and scale>0 and ia>=24
            p1,p2,neck=b.high.loc[a],b.high.loc[z],b.low.loc[m]
            prior=b.iloc[ia-24:ia]; up=(p1-prior.close.iloc[0])/scale
            distinct=all(j>=3 and j+3<=idet and b.high.iloc[j]==b.high.iloc[j-3:j+4].max() for j in (ia,iz))
            trough=im>=3 and im+3<=idet and b.low.iloc[im]==b.low.iloc[im-3:im+4].min()
            d.update(peak1_time=a,peak2_time=z,neck_time=m,peak1=p1,peak2=p2,neckline=neck,atr=scale,prior_rise_atr=up,peak_gap_atr=abs(p1-p2)/scale,depth_atr=(min(p1,p2)-neck)/scale,separation_bars=iz-ia,prior_uptrend=up>=2,two_distinct_peaks=distinct,similar_peak_heights=abs(p1-p2)<=1.5*scale,intervening_trough=trough and min(p1,p2)-neck>=scale,peak2_volume_ratio=b.volume.loc[z]/b.volume.loc[a] if b.volume.loc[a]>0 else np.nan)
            checks=['prior_uptrend','two_distinct_peaks','similar_peak_heights','intervening_trough']; d['status']='PASS_PROXY' if all(d[x] for x in checks) else 'FAIL_PROXY'; d['failed_checks']=';'.join(x for x in checks if not d[x])
            for ts,bar in b.iloc[ia-24:idet+1].iterrows(): evidence.append(dict(review_id=r.review_id,closed_at=ts,**bar.to_dict()))
        except (ValueError,KeyError,TypeError,AssertionError,SyntaxError) as e: d['error']=str(e) or 'Missing or invalid anchors/warmup'
        rows.append(d); progress(i,len(c))
    g=pd.DataFrame(rows); t=t.merge(g,on='review_id',how='left',validate='many_to_one'); t['status']=t.status.fillna('UNVERIFIED'); t['neckline_close_before_entry']=pd.NA; t['first_break_close']=pd.NaT
    for i,r in t.iterrows():
        if pd.isna(r.get('neckline')): continue
        # Closed-bar timestamps; entry is open timestamp. No candle after entry used.
        q=b.loc[pd.Timestamp(r.peak2_time):pd.Timestamp(r.entry_time)]; hit=q[q.close<r.neckline]; t.at[i,'neckline_close_before_entry']=not hit.empty
        if not hit.empty:t.at[i,'first_break_close']=hit.index[0]
    t['outcome']=np.where(t.fixed_100_pnl>0,'WIN',np.where(t.fixed_100_pnl<0,'LOSS','FLAT'))
    summary=t.groupby(['status','neckline_close_before_entry','outcome'],dropna=False).agg(trades=('review_id','size'),fixed_pnl=('fixed_100_pnl','sum')).reset_index()
    return {'geometry_candidates':g,'trade_geometry':t,'geometry_summary':summary,'skipped_geometry':k.merge(g,on='review_id',how='left'),'candle_evidence':pd.DataFrame(evidence)}
