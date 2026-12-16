"""Bull flag recognition only. No trades, no future candles in detector."""
import numpy as np
import pandas as pd

def bars15(data,start,end):
    b=data[['timestamp','open','high','low','close']].sort_values('timestamp').copy()
    b=b[b.timestamp.between(start-30*86400,end-60)]
    if b.empty or b.timestamp.iloc[0]>start or b.timestamp.iloc[-1]!=end-60 or not b.timestamp.diff().dropna().eq(60).all(): raise ValueError('Missing 1m candles in selected interval or available warmup')
    if not np.isfinite(b.to_numpy()).all() or not ((b.low>0)&(b.high>=b[['open','close','low']].max(axis=1))&(b.low<=b[['open','close','high']].min(axis=1))).all(): raise ValueError('Invalid OHLC')
    b.index=pd.to_datetime(b.pop('timestamp'),unit='s',utc=True)
    g=b.resample('15min',closed='left',label='right'); return g.agg({'open':'first','high':'max','low':'min','close':'last'})[g.size()==15]

def detect(b,progress=lambda n,t:None):
    h,l,c=(b[k].to_numpy() for k in ('high','low','close')); prev=np.r_[c[:1],c[:-1]]; atr=pd.Series(np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev)))).rolling(14).mean().to_numpy(); rows=[]; last=-100
    for i in range(35,len(b)):
        if i%500==0 or i==len(b)-1: progress(i+1,len(b))
        a=atr[i]; best=None
        if not np.isfinite(a) or a<=0: continue
        for f in (6,9,12,16):
            # A valid pole is required regardless of channel fit. Skip impossible fits.
            p=i-f
            if all(c[p]-c[p-k]<3*a for k in (8,12,18)): continue
            x=np.arange(f+1); u=h[p:i+1]; v=l[p:i+1]; su,bu=np.polyfit(x,u,1); sl,bl=np.polyfit(x,v,1)
            if not (-.35*a<=su<0 and -.35*a<=sl<0 and abs(su-sl)<=.12*a): continue
            width=bu-bl
            if not .5*a<=width<=3*a or bu+su*f<=bl+sl*f: continue
            err=max(np.sqrt(np.mean((u-(bu+su*x))**2)),np.sqrt(np.mean((v-(bl+sl*x))**2)))
            if err>.65*a: continue
            for k in (8,12,18):
                s=p-k; pole=c[p]-c[s]; path=np.abs(np.diff(c[s:p+1])).sum()
                if pole<3*a or path<=0 or pole/path<.65: continue
                depth=(h[p]-min(v))/pole
                if not .1<=depth<=.55: continue
                if h[p]<max(h[s:p+1])-.5*a: continue
                score=pole/a-err/a
                r=dict(detected_at=b.index[i],pole_start=b.index[s],flag_start=b.index[p],flag_end=b.index[i],upper_start=bu,upper_end=bu+su*f,lower_start=bl,lower_end=bl+sl*f,pole_atr=pole/a,retracement=depth,fit_error_atr=err/a,score=score)
                if best is None or score>best['score']: best=r
        if best is not None and i-last>=8: rows.append(best); last=i
    return pd.DataFrame(rows,columns=['detected_at','pole_start','flag_start','flag_end','upper_start','upper_end','lower_start','lower_end','pole_atr','retracement','fit_error_atr','score'])

def review_windows(b,d,start,end,block=96):
    # Exhaustive disjoint review cores, with left context in UI. No detector-based sampling.
    idx=b.index[(b.index>start)&(b.index<=end)]; rows=[]
    for j in range(0,len(idx),block):
        a,z=idx[j],idx[min(j+block-1,len(idx)-1)]; rows.append(dict(window_id=str(a),start=a,end=z,detected=int(d.detected_at.between(a,z).sum())))
    return pd.DataFrame(rows)

def metrics(labels):
    # Human event counts, not candle classification. Only completed exhaustive windows.
    q=labels[labels['complete']==True]; tp=int(q.tp.sum()); fp=int(q.fp.sum()); fn=int(q.fn.sum()); return dict(reviewed=len(q),tp=tp,fp=fp,fn=fn,precision=tp/(tp+fp) if tp+fp else None,recall=tp/(tp+fn) if tp+fn else None)
