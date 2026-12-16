"""Recognition audit of frozen 3.08.5 results; no trade execution."""
import pandas as pd
import numpy as np
import zipfile

def audit(source):
    with zipfile.ZipFile(source) as z:
        p=pd.read_csv(z.open('patterns.csv')); b=pd.read_csv(z.open('candles.csv')); s=pd.read_csv(z.open('swings.csv'))
    for c in ['first_peak','second_peak','detected_at','breakout_at','retest_at','failure_at']:
        p[c]=pd.to_datetime(p[c],utc=True,errors='coerce')
    b.time=pd.to_datetime(b.time,utc=True); b=b.sort_values('time').reset_index(drop=True)
    s.confirmed_at=pd.to_datetime(s.confirmed_at,utc=True); s.pivot_close=pd.to_datetime(s.pivot_close,utc=True)
    pos={t:i for i,t in enumerate(b.time)}; rows=[]
    for r in p.itertuples():
        x=pos[r.first_peak]; prior=s[(s.confirmed_at<=r.first_peak)&(s.pivot_close<r.first_peak)&(s.pivot_close>=b.time.iloc[max(0,x-100)])]
        out=dict(review_id=r.review_id,original_significance=r.significance)
        for scale in ['internal','external']:
            q=prior[prior.scale==scale].sort_values('pivot_close').drop_duplicates(['pivot_close','side']); h=q[q.side=='high']; l=q[q.side=='low']; chain=False; duration=0; rise=np.nan
            if len(h)>=2 and len(l)>=2:
                h1,h2=h.iloc[-2],h.iloc[-1]; l1,l2=l.iloc[-2],l.iloc[-1]
                chain=bool(l1.pivot_close<h1.pivot_close<l2.pivot_close<h2.pivot_close and h2.price>h1.price and l2.price>l1.price and b.high.iloc[x]>h2.price)
                duration=x-pos[l1.pivot_close]; rise=(b.high.iloc[x]-l1.price)/r.atr
            out.update({scale+'_chain':chain,scale+'_duration':duration,scale+'_rise_atr':rise})
        out['refined_significance']='rejected_original' if r.significance=='rejected' else 'major_candidate' if out['external_chain'] and out['external_duration']>=12 and out['external_rise_atr']>=4 else 'local_candidate' if out['internal_chain'] and out['internal_duration']>=6 and out['internal_rise_atr']>=2 else 'needs_trend_review'
        out.update(breakdown_seen=pd.notna(r.breakout_at),retest_seen=pd.notna(r.retest_at),invalidation_seen=pd.notna(r.failure_at)); rows.append(out)
    a=p.merge(pd.DataFrame(rows),on='review_id'); known=set(zip(p.first_peak,p.second_peak)); missed=[]
    # Alternative symmetric five-bar pivot detector, confirmed only after five subsequent bars.
    hi=b.high.to_numpy(); lo=b.low.to_numpy(); tr=pd.concat([b.high-b.low,(b.high-b.close.shift()).abs(),(b.low-b.close.shift()).abs()],axis=1).max(axis=1).rolling(14).mean(); peaks=[]
    for j in range(5,len(b)-5):
        if hi[j]!=max(hi[j-5:j+6]) or np.argmax(hi[j-5:j+6])!=5: continue
        for i in reversed(peaks):
            if j-i>100: break
            if j-i<6 or not np.isfinite(tr.iloc[i]) or tr.iloc[i]<=0: continue
            z=i+1+int(np.argmin(lo[i+1:j])); atr=tr.iloc[i]
            if abs(hi[i]-hi[j])<=.6*atr and min(hi[i],hi[j])-lo[z]>=atr and p.detected_at.min()<=b.time.iloc[j+5]<=p.detected_at.max():
                if (b.time.iloc[i],b.time.iloc[j]) not in known: missed.append(dict(review_id=f'ALT{len(missed)+1}',first_peak=b.time.iloc[i],second_peak=b.time.iloc[j],valley=b.time.iloc[z],detected_at=b.time.iloc[j+5],upper=max(hi[i],hi[j]),neckline=lo[z],status='unverified_alternative_candidate'))
        peaks.append(j)
    m=pd.DataFrame(missed,columns=['review_id','first_peak','second_peak','valley','detected_at','upper','neckline','status']); labels=pd.concat([a[['review_id','first_peak','second_peak','detected_at']],m[['review_id','first_peak','second_peak','detected_at']]],ignore_index=True).assign(manual_valid='',manual_reason='')
    return a,m,labels,b
