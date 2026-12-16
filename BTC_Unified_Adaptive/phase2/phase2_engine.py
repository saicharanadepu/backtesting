"""Phase 2.01: causal, experimental bull flag research; no live execution."""
import numpy as np
import pandas as pd
from phase1_v113 import states

METHODS=('early','breakout','retest')

def features(f):
    c=f.close; h=f.high; l=f.low
    atr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1).rolling(14).mean()
    # Pole: six bars ending before the six-bar flag. All formation bounds are prior bars.
    pole=c.shift(7)-c.shift(13); top=h.shift(1).rolling(6).max(); bottom=l.shift(1).rolling(6).min()
    retr=(c.shift(7)-bottom)/pole.replace(0,np.nan)
    flag=(pole>=2*atr.shift(7)) & (retr.between(.1,.65)) & (c.shift(1)<c.shift(7)) & ((top-bottom)<=.8*pole)
    eff=(c-c.shift(19)).abs()/c.diff().abs().rolling(19).sum().replace(0,np.nan)
    regime=pd.Series(np.select([eff<=.25,eff>=.55],['SIDEWAYS','TRENDING'],default='TRANSITION'),index=f.index).where(eff.notna(),'UNKNOWN')
    return pd.DataFrame({'atr':atr,'top':top,'bottom':bottom,'flag':flag.fillna(False),'regime':regime,'early':flag & (c>h.shift(1)) & (c<top),'breakout':flag & (c>top)},index=f.index)

def signals(f,q):
    rows=[]; pending=None; last={}; active=False; ident=0
    for i,(t,b) in enumerate(f.iterrows()):
        x=q.loc[t]
        if not x.flag: active=False
        elif not active: ident+=1; active=True
        if pending is not None:
            j,level,stop,pid=pending
            if i-j>6 or b.low<=stop: pending=None
            elif b.low<=level and b.close>level:
                rows.append((t,i,'retest',stop,pid)); pending=None
        for m in ('early','breakout'):
            if bool(x[m]) and last.get(m)!=ident:
                rows.append((t,i,m,float(x.bottom-.25*x.atr),ident)); last[m]=ident
                if m=='breakout': pending=(i,x.top,float(x.bottom-.25*x.atr),ident)
    return pd.DataFrame(rows,columns=['signal_time','i','method','stop','formation_id'])

def replay(f,sig,start,end,fee=.0004,slip=.0002,hold=24):
    rows=[]; rejected=[]
    for method in METHODS:
        busy=-1
        for s in sig[sig.method==method].itertuples():
            if not start<s.signal_time<=end: continue
            i=s.i+1
            if i<=busy or i>=len(f) or f.index[i]>end:
                rejected.append((s.signal_time,method,'OVERLAP' if i<=busy else 'NO_NEXT_BAR')); continue
            entry=float(f.open.iloc[i])*(1+slip); risk=entry-s.stop
            if not np.isfinite(risk) or risk<=0:
                rejected.append((s.signal_time,method,'INVALID_STOP')); continue
            target=entry+2*risk; outcome='OPEN'; exitp=np.nan; j=i
            for j in range(i,min(i+hold,len(f))):
                if f.index[j]>end: j-=1; break
                b=f.iloc[j]
                if b.low<=s.stop: outcome='SL'; exitp=min(float(b.open),s.stop)*(1-slip); break
                if b.high>=target: outcome='TP2'; exitp=target*(1-slip); break
                if j==i+hold-1: outcome='EXPIRY'; exitp=float(b.close)*(1-slip)
            busy=j
            net=(exitp-entry-fee*(entry+exitp))/risk if np.isfinite(exitp) else np.nan
            rows.append(dict(signal_time=s.signal_time,entry_time=f.index[i],exit_time=f.index[j],method=method,formation_id=s.formation_id,side='BUY',entry=entry,stop=s.stop,target=target,exit=exitp,outcome=outcome,net_r=net))
    return pd.DataFrame(rows,columns=['signal_time','entry_time','exit_time','method','formation_id','side','entry','stop','target','exit','outcome','net_r']),pd.DataFrame(rejected,columns=['signal_time','method','reason'])

def run(frames,start,end,fee=.0004,slip=.0002,minimum=500,progress=lambda x:None):
    f=frames['setup']; progress('Compute frozen V1.13 context'); d=states(frames['direction']).external_direction.reindex(f.index,method='ffill').fillna('UNKNOWN')
    progress('Detect causal bull flag candidates'); q=features(f); s=signals(f,q); cut=len(f)//2
    pd.testing.assert_frame_equal(q.iloc[:cut],features(f.iloc[:cut])); pd.testing.assert_frame_equal(s[s.i<cut].reset_index(drop=True),signals(f.iloc[:cut],q.iloc[:cut]).reset_index(drop=True),check_dtype=False)
    s['signal_time']=pd.to_datetime(s.signal_time,utc=True); s['direction']=s.signal_time.map(d); s['regime']=s.signal_time.map(q.regime)
    progress('Replay independent entry methods'); trades,rejected=replay(f,s,start,end,fee,slip); trades['signal_time']=pd.to_datetime(trades.signal_time,utc=True); trades['exit_time']=pd.to_datetime(trades.exit_time,utc=True); trades=trades.merge(s[['signal_time','method','direction','regime']],on=['signal_time','method'],how='left'); split=start+(end-start)*.7
    trades['sample']=np.where(trades.signal_time<=split,'development','holdout'); trades.loc[(trades.signal_time<=split)&(trades.exit_time>split),'sample']='boundary_excluded'
    progress('Aggregate situation performance'); rows=[]
    for keys,g in trades.groupby(['method','direction','regime','sample']):
        closed=g[g.outcome.isin(['TP2','SL'])]; n=len(closed); wr=100*closed.outcome.eq('TP2').mean() if n else np.nan; r=g.sort_values('exit_time').net_r.dropna(); eq=pd.concat([pd.Series([0.]),r.reset_index(drop=True).cumsum()],ignore_index=True); loss=-r[r<0].sum(); gain=r[r>0].sum()
        rows.append(dict(zip(['method','direction','regime','sample'],keys),trades=len(g),completed=n,win_rate=wr,expiry=g.outcome.eq('EXPIRY').sum(),open=g.outcome.eq('OPEN').sum(),net_r=r.sum(),expectancy=r.mean(),profit_factor=gain/loss if loss else np.nan,max_drawdown_r=(eq.cummax()-eq).max(),screen='INSUFFICIENT' if n<minimum else 'REJECT' if wr<20 else 'SCREEN_PASS'))
    summary=pd.DataFrame(rows,columns=['method','direction','regime','sample','trades','completed','win_rate','expiry','open','net_r','expectancy','profit_factor','max_drawdown_r','screen']); return {'signals':s[(s.signal_time>start)&(s.signal_time<=end)],'trades':trades,'rejected':rejected,'summary':summary}
