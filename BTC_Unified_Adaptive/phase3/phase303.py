"""Causal RSI/momentum hypotheses; thresholds are experimental, not book-validated."""
import numpy as np
import pandas as pd
RULES=('rsi_mid','rsi_slope','rsi_accel','regular_div','hidden_div','rsi_recovery','htf_rsi','momentum','exhaustion','combined')
def rsi(c):
    d=c.diff(); g=d.clip(lower=0).ewm(alpha=1/14,adjust=False,min_periods=14).mean(); l=(-d.clip(upper=0)).ewm(alpha=1/14,adjust=False,min_periods=14).mean()
    return (100-100/(1+g/l)).mask((g==0)&(l==0),50)
def features(b):
    c=b.close; x=pd.DataFrame(index=b.index); x['rsi']=rsi(c); x['slope']=x.rsi.diff(3); x['accel']=x.slope.diff(3); x['momentum']=c.pct_change(5); x['previous_rsi']=x.rsi.shift(3)
    h=c.resample('1h',label='right',closed='left').last(); x['htf_rsi']=rsi(h).reindex(b.index+pd.Timedelta(minutes=15),method='ffill').to_numpy()
    for side,col in [(1,'low'),(-1,'high')]:
        p=b[col]; pivot=p.eq(p.rolling(5,center=True).min() if side==1 else p.rolling(5,center=True).max()); a=pd.DataFrame({'p':p.where(pivot),'r':x.rsi.where(pivot)}).dropna(); prev=a.shift(); dp=side*(a.p-prev.p); dr=side*(a.r-prev.r)
        for name,mask in [('regular_div',(dp<0)&(dr>0)),('hidden_div',(dp>0)&(dr<0))]:
            events=pd.Series(mask.to_numpy(),index=a.index+pd.Timedelta(minutes=30)); x[f'{name}_{side}']=events.reindex(b.index).fillna(False).rolling(12,min_periods=1).max().astype(bool)
    return x

def make_rule(x,name,regime=False):
    def check(r,k):
        a=x.iloc[k]; s=int(r.side); v=a.rsi
        if regime and str(r.context_regime).upper() not in ('TREND','PULLBACK'): return False,'regime_reject'
        tests={'rsi_mid':s*(v-50)>0,'rsi_slope':s*a.slope>0,'rsi_accel':s*a.accel>0,'regular_div':a[f'regular_div_{s}'],'hidden_div':a[f'hidden_div_{s}'],'rsi_recovery':s*(v-50)>0 and s*(a.previous_rsi-50)<=0,'htf_rsi':s*(a.htf_rsi-50)>0,'momentum':s*a.momentum>0,'exhaustion':v<70 if s==1 else v>30}
        keys=('rsi_mid','rsi_slope','htf_rsi','momentum','exhaustion') if name=='combined' else (name,)
        failed=[key for key in keys if not tests[key]]
        return not failed,'indicator_reject:'+','.join(failed)
    return check

def decisions(summary):
    rows=[]
    for r in summary.itertuples():
        if not str(r.rule).startswith('R:'): continue
        base='regime' if r.rule.endswith(':regime') else 'baseline'
        q=summary[(summary.side==r.side)&(summary.entry==r.entry)&(summary.atr_buffer==r.atr_buffer)&(summary.rule==base)].iloc[0]
        better=r.net_pnl>q.net_pnl and r.expectancy>q.expectancy and r.drawdown_pct<=q.drawdown_pct and r.net_pnl>0
        status='PROMISING_UNVALIDATED' if better else 'DEPRIORITIZE_UNVALIDATED'
        if r.resolved>=500 and r.target_rate_pct<20: status='REJECT_SCREEN'
        if r.resolved<30: status='INSUFFICIENT_SAMPLE'
        rows.append(dict(config=r.config,control=q.config,decision=status,resolved=r.resolved,delta_pnl=r.net_pnl-q.net_pnl,delta_expectancy=r.expectancy-q.expectancy,delta_drawdown=r.drawdown_pct-q.drawdown_pct,validated=False))
    return pd.DataFrame(rows)
