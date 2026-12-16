import pandas as pd
from phase301 import run as simulate
def run(out,src,patterns):
    b=pd.read_csv(src/'price15.csv')
    b.index=pd.to_datetime(b.utc_close,utc=True)-pd.Timedelta(minutes=15)
    b['atr']=pd.concat([b.high-b.low,(b.high-b.close.shift()).abs(),(b.low-b.close.shift()).abs()],axis=1).max(axis=1).rolling(14).mean()
    f=pd.read_csv(patterns/'patterns.csv')
    f=f.loc[f.eligible.eq(True)].copy()
    f.detected_at=pd.to_datetime(f.detected_at,utc=True)
    rows=[]
    for pattern,side in [('Bull Flag Continuation',1),('Bear Flag Continuation',-1),('Double Top',-1)]:
        g=f[f.pattern==pattern]
        for mode in ['early','breakout','retest']:
            key=pattern.replace(' ','_')+'_'+mode
            t,s=simulate(b,g,side,mode,2,.25,.0005,.0002,.01,10000)
            if len(t)+len(s)!=len(g):raise ValueError('Unaccounted candidates')
            t.to_csv(out/(key+'_trades.csv'),index=False)
            s.to_csv(out/(key+'_skips.csv'),index=False)
            rows.append([key,len(g),len(t),len(s)])
    summary=pd.DataFrame(rows,columns=['experiment','candidates','trades','skips'])
    summary.to_csv(out/'summary.csv',index=False)
    print(summary.to_string(index=False))
