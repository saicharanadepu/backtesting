"""V4.4 exploratory fusion of positive V4.0 replay concepts."""
import itertools,io,zipfile
from pathlib import Path
import numpy as np
import pandas as pd
from local_geometry_entries import simulate_entries
from research_versions.v39_multi import context,stats
from trade_execution_policy import enforce

# Frozen from the supplied V4.0 individual report; not validated champions.
GROUPS={
 ('Ascending Channel','Breakout',1): [('momentum',.25),('displacement',.25),('both',.25),('momentum',.1),('displacement',.1),('displacement_mixed',.25)],
 ('Resistance to Support Flip','Breakout',1): [('displacement',.25),('displacement_mixed',.25)],
 ('Accumulation Breakout','Breakout',1): [('displacement_mixed',.25)],
 ('Bull Flag Continuation','Breakout',1): [('displacement_mixed',.25)],
 ('Bull Flag Continuation','Early',1): [('displacement',.25)]
}
def run(frame,found,step,start,end,tf,report_dir,check_cancel):
    import streamlit as st
    if tf!='15M' or (start,end)!=(1593475200,1640995200):
        st.warning('V4.5 discovery requires original 15M June 30 2020–December 31 2021 scope.')
        return
    path=Path(report_dir); path.mkdir(parents=True,exist_ok=True)
    frame=frame[frame.timestamp+step<=end].reset_index(drop=True)
    indexed=found[found.pattern.eq('Ascending Channel')].reset_index(drop=True).copy()
    if indexed.empty: return
    names=indexed.pattern.to_dict(); indexed['pattern']=indexed.index.astype(str)
    o,h,l,c=[frame[k].astype(float) for k in ('open','high','low','close')]
    atr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1).rolling(14).mean()
    f=pd.DataFrame({'signal_at':frame.timestamp,'momentum':c-c.shift(3)>=.5*atr,'displacement':(c-o>=.7*atr)&(c>c.shift())})
    ctx=context(frame,step,14400)
    ctx['mixed']=ctx.swing_structure.eq('MIXED') & ~ctx.recent_event.astype(str).str.contains('CHOCH',case=False,na=False)
    trials=[('Control',False,float('inf'),80,2.),('Previous pivot',True,float('inf'),80,2.)]
    for cap in (float('inf'),12):
        for horizon in (80,120,160):
            for rr in (2.,2.5,3.):
                if cap==float('inf') and horizon==80 and rr==2.: continue
                trials.append((f'Pivot cap={cap} horizon={horizon} RR={rr}',True,cap,horizon,rr))
    candidates=[]
    for label,nearest,cap,horizon,rr in trials:
        check_cancel()
        q=simulate_entries(frame,indexed,buffer=.25,nearest=nearest,max_risk=cap,horizon=horizon,rr=rr).merge(f,on='signal_at',how='left')
        q['formation_id']=q.pattern.astype(int); q['pattern']=q.formation_id.map(names)
        q=q[(q.signal_at>=start)&(q.entry_at<end)&(q.method=='Breakout')&(q.side==1)&q.momentum.fillna(False)&q.displacement.fillna(False)].copy()
        q['known_at']=q.signal_at+step
        q=pd.merge_asof(q.sort_values('known_at'),ctx[['available','mixed']].sort_values('available'),left_on='known_at',right_on='available',direction='backward',tolerance=14399)
        q=q[q.mixed.fillna(False)].sort_values(['entry_at','signal_at','formation_id','method'],kind='stable').drop_duplicates(['entry_at','side'])
        if q.empty: continue
        e,_=enforce(q)
        candidates.append((label,horizon,rr,q,stats(e)))
    eligible=[x for x in candidates if x[4]['closed']>=50 and x[4]['profit_factor']>=1.2 and x[4]['net_r']>0]
    if not eligible:
        st.warning('No eligible V4.4 control.'); return
    label,horizon,rr,q,base=max(eligible,key=lambda x:x[4]['net_r'])
    st.caption('Automatically selected in-sample control: '+label)
    settings=[('Control',0,0,False,False),('BE 0.5R',.5,0,False,False),('BE 1R',1,0,False,False),('BE 1.5R',1.5,0,False,False),('ATR trail',0,2,False,False),('Pivot trail',0,0,True,False),('Half at 1R',0,0,False,True),('Combined',1,2,False,True)]
    t=frame.timestamp.to_numpy(); O,H,L,C=[x.to_numpy() for x in (o,h,l,c)]; A=atr.to_numpy()
    rows=[]; diagnostics=[]; yearly=[]
    for name,be,trail,pivot,partial in settings:
        check_cancel()
        out=[]
        for d in q.to_dict('records'):
            i=int(np.searchsorted(t,d['entry_at'])); entry=d['entry']; risk=entry-d['sl']; stop=d['sl']; target=d['tp']; remaining=1.; realized=0.; peak=entry
            limit=min(len(t),i+horizon); status='TIMEOUT' if limit-i==horizon else 'CENSORED'
            for j in range(i,limit):
                raw=C[j]
                if L[j]<=stop:
                    raw=min(O[j],stop); status='SL'; break
                if H[j]>=target:
                    raw=target; status='TP'
                    if partial and remaining==1 and target>=entry+risk:
                        px=(entry+risk)*.9995; realized=.5*(px-entry-.001*(entry+px))/risk; remaining=.5
                    break
                if partial and remaining==1 and H[j]>=entry+risk:
                    px=(entry+risk)*.9995; realized=.5*(px-entry-.001*(entry+px))/risk; remaining=.5
                peak=max(peak,H[j])
                proposed=stop
                if be and peak>=entry+be*risk: proposed=max(proposed,entry*1.001/(.9995*.999))
                if trail and peak>=entry+risk and np.isfinite(A[j]): proposed=max(proposed,peak-trail*A[j])
                if pivot and j>=i+4 and L[j-2]<min(L[j-4:j-2]) and L[j-2]<min(L[j-1:j+1]) and np.isfinite(A[j]): proposed=max(proposed,L[j-2]-.25*A[j])
                if proposed<C[j]: stop=proposed
            px=raw*.9995
            d.update(exit_at=int(t[j]),exit_price=px,status=status,net_r=realized+remaining*(px-entry-.001*(entry+px))/risk if status!='CENSORED' else np.nan)
            out.append(d)
        e,_=enforce(pd.DataFrame(out))
        rows.append(dict(experiment=name,control=label,**stats(e)))
        diagnostics.append(e.groupby('status').net_r.agg(['count','sum','mean']).reset_index().assign(experiment=name))
        yearly.append(e.assign(year=pd.to_datetime(e.entry_at,unit='s',utc=True).dt.year).groupby('year').net_r.agg(['count','sum','mean']).reset_index().assign(experiment=name))
    report=pd.DataFrame(rows); control=report.iloc[0]
    report['delta_net_r']=report.net_r-control.net_r
    report['decision']=np.where((report.closed>=50)&(report.profit_factor>=1.2)&(report.net_r>control.net_r)&(report.drawdown_r<=control.drawdown_r),'Candidate improvement','Retain control / review')
    report.to_csv(path/'v45_comparison.csv',index=False)
    pd.concat(diagnostics).to_csv(path/'v45_exit_diagnostics.csv',index=False)
    pd.concat(yearly).to_csv(path/'v45_yearly.csv',index=False)
    st.dataframe(report,hide_index=True)
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
        for p in path.glob('v45_*.csv'): z.write(p,p.name)
    st.download_button('Download V4.5 compact report',buf.getvalue(),'V45_15M.zip')
