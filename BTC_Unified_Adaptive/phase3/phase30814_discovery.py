import numpy as np
import pandas as pd

def discover(rec,start,end):
    c=rec['candles'].copy(); c['time']=pd.to_datetime(c.time,utc=True); c=c.sort_values('time').reset_index(drop=True)
    h,l,cl=[c[k].to_numpy() for k in ('high','low','close')]; times=c.time
    atr=pd.concat([c.high-c.low,(c.high-c.close.shift()).abs(),(c.low-c.close.shift()).abs()],axis=1).max(axis=1).rolling(14).mean().to_numpy()
    known=pd.concat([rec['patterns'],rec['recovered_patterns']],ignore_index=True); pairs={(pd.Timestamp(a),pd.Timestamp(b)) for a,b in zip(known.first_peak,known.second_peak)}
    rows=[]; peaks=[]
    for i in range(6,len(c)):
        p=i-3
        if h[p]!=max(h[p-3:i+1]) or np.argmax(h[p-3:i+1])!=3: continue
        peaks=[q for q in peaks if p-q<=96]
        if start<=times.iloc[i]<end and np.isfinite(atr[i]) and atr[i]>0:
            for q in peaks:
                if p-q<6: continue
                v=q+1+int(np.argmin(l[q+1:p])); a=max(0,q-48); anchor=a+int(np.argmin(l[a:q])); gap=abs(h[p]-h[q])/atr[i]; depth=(min(h[p],h[q])-l[v])/atr[i]; rise=(h[q]-l[anchor])/atr[i]
                if gap>1 or depth<1.5 or rise<2 or q-anchor<3: continue
                rows.append(dict(review_id=f'IND{q}_{p}',first_peak=times.iloc[q],second_peak=times.iloc[p],valley=times.iloc[v],detected_at=times.iloc[i],upper=max(h[p],h[q]),neckline=l[v],atr=atr[i],peak_gap_atr=gap,depth_atr=depth,prior_rise_atr=rise,prior_duration_bars=q-anchor,exact_known=(times.iloc[q],times.iloc[p]) in pairs,manual_valid='unreviewed'))
        peaks.append(p)
    return pd.DataFrame(rows,columns=['review_id','first_peak','second_peak','valley','detected_at','upper','neckline','atr','peak_gap_atr','depth_atr','prior_rise_atr','prior_duration_bars','exact_known','manual_valid'])

def audit(rec,data,start,end):
    p=discover(rec,start,end); rec['independent_discovery']=p
    m=data[['timestamp','open','high','low','close']].copy(); m.index=pd.to_datetime(m.pop('timestamp'),unit='s',utc=True); m=m.sort_index(); rows=[]
    for r in p.itertuples():
        if r.exact_known: continue
        t=r.detected_at; path=m.loc[(m.index>=t)&(m.index<min(end,t+pd.Timedelta(hours=12)))]; expected=pd.date_range(t,periods=720,freq='min')
        if len(path)!=720 or not (path.index==expected).all(): rows.append(dict(review_id=r.review_id,status='incomplete')); continue
        entry=path.open.iloc[0]*.9998; stop=r.upper+.25*r.atr; risk=stop-entry; target=entry-2*risk
        if risk<=0 or target<=0: rows.append(dict(review_id=r.review_id,status='invalid_risk')); continue
        hits=path[(path.high>=stop)|(path.low<=target)]; reason='timeout'; price=path.close.iloc[-1]; exit_time=path.index[-1]
        if not hits.empty:
            x=hits.iloc[0]; reason='stop' if x.high>=stop else 'target'; price=stop if reason=='stop' else target; exit_time=hits.index[0]
        price*=1.0002; net=(entry-price-.0005*(entry+price))/risk
        rows.append(dict(review_id=r.review_id,status=reason,entry_time=t,exit_time=exit_time,entry=entry,stop=stop,target=target,net_r=net))
    rec['independent_counterfactual']=pd.DataFrame(rows); rec['independent_status']=pd.DataFrame([dict(candidates=len(p),exact_known=int(p.exact_known.sum()),new_exact_pairs=int((~p.exact_known).sum()),manual_validation=False,portfolio_replay=False)])
    return rec
