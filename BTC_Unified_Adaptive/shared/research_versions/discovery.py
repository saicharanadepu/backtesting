"""Experimental V9–V16 causal pattern research. No live execution."""
import itertools, hashlib, json
from pathlib import Path
import numpy as np
import pandas as pd
from local_geometry_entries import simulate_entries, swing_structure_context
from trade_execution_policy import enforce
from research_versions.v39_multi import stats
from research_versions.v8_data import audit,features
from research_versions.v8_inputs import lower_features
from research_versions.discovery_learning import predict,trailing

def atomic(d,p):
    q=p.with_suffix('.tmp'); d.to_csv(q,index=False); q.replace(p)

def feature_table(frame,step,base=None):
    c,h,l,o,v=[frame[k].astype(float) for k in ['close','high','low','open','volume']]
    atr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1).rolling(14).mean()
    ema=c.ewm(span=50,adjust=False,min_periods=50).mean(); delta=c.diff(); gain=delta.clip(lower=0).rolling(14).mean(); loss=-delta.clip(upper=0).rolling(14).mean()
    rsi=100*gain/(gain+loss).replace(0,np.nan)
    f=pd.DataFrame({'signal_at':frame.timestamp,'trend':(c-ema)/atr,'slope':ema.diff(3)/atr,'momentum':c.diff(3)/atr,'rsi':rsi-50,'volume':v/v.shift().rolling(20).median().replace(0,np.nan),'body':(c-o)/atr,'volatility':atr/atr.shift().rolling(50).median(),'buy_sweep':(l<l.shift().rolling(20).min())&(c>l.shift().rolling(20).min()),'sell_sweep':(h>h.shift().rolling(20).max())&(c<h.shift().rolling(20).max())})
    f['structure']=swing_structure_context(frame).swing_structure.to_numpy()
    f['regime']=np.select([(f.trend>0)&(f.slope>0),(f.trend<0)&(f.slope<0)],['BULL','BEAR'],default='MIXED')
    f['phase']=np.select([f.volatility>1.5,f.volatility<.7],['HIGH','LOW'],default='NORMAL')
    for seconds in (3600,14400,86400):
        if seconds<=step or seconds%step: continue
        bucket=frame.timestamp//seconds*seconds
        g=frame.groupby(bucket).agg(close=('close','last'),count=('close','size')).reset_index(); g.columns=['bucket','close','count']; g=g[g['count']==seconds//step].copy(); g['known']=g.bucket+seconds; g['htf'+str(seconds)]=g.close.pct_change(3).where(g.bucket.diff(3)==3*seconds)
        f=pd.merge_asof(f.assign(known=f.signal_at+step),g[['known','htf'+str(seconds)]],on='known',direction='backward',tolerance=seconds-1).drop(columns='known')
    return f.merge(features(frame),on='signal_at').merge(lower_features(base,frame,step),on='signal_at')

def flags(q,side):
    d={'trend':side*q.trend>0,'slope':side*q.slope>0,'momentum':side*q.momentum>0,'rsi':side*q.rsi>0,'volume':q.volume>=1.25,'body':side*q.body>.5,'structure':q.structure.eq('BULL' if side==1 else 'BEAR'),'sweep':q.buy_sweep if side==1 else q.sell_sweep,'geometry':q.geometry_score>=75}
    for k in ['delta_ratio','ltf_momentum','htf3600','htf14400','htf86400']:
        if k in q and q[k].notna().any(): d[k]=side*q[k]>0
    return pd.DataFrame(d,index=q.index).fillna(False)

def split(q,a,b,step):
    q=q[(q.signal_at>=a)&(q.entry_at>=a)&(q.entry_at<b)].copy(); m=q.exit_at+step>b; q.loc[m,'status']='CENSORED'; q.loc[m,'net_r']=np.nan; return q

def rank(q):
    n=q['closed']; p=q['wins']/max(n,1); return (p+1.92/max(n,1)-1.96*np.sqrt(p*(1-p)/max(n,1)+.9604/max(n,1)**2))/(1+3.84/max(n,1)) if n else -1

def portfolio(q):
    if q.empty:return q
    return enforce(q.sort_values(['entry_at','priority'],ascending=[True,False]).drop_duplicates('entry_at'))[0]

def run(version,frame,found,step,start,end,tf,report_dir,check_cancel,base_frame=None):
    import streamlit as st
    path=Path(report_dir); path.mkdir(parents=True,exist_ok=True)
    frame=frame[frame.timestamp+step<=end].reset_index(drop=True)
    if not audit(frame,step)['ok']: st.error('Data integrity failed'); return False
    cuts=[int(start+(end-start)*p) for p in (0,.5,.7,1)]
    f=feature_table(frame,step,base_frame); rows=[]; decisions=[]; baseline_trades=[]; audits=[]; selected=[]; held=[]; calibration=[]; coverage=[]; rolling=[]; progress=st.progress(0.)
    from regime_research_v11 import classify, evaluate
    f['research_regime']=classify(f)
    regime_rows=[]; regime_evidence=[]
    htf_rows=[]; htf_evidence=[]
    if step<3600 and 3600%step==0:
        from htf_context import context, compare
        f=f.merge(context(frame,step),on="signal_at",how="left")
    timeline=f[['signal_at','research_regime','regime','trend','slope','momentum','structure']].copy()
    timeline=timeline[timeline.signal_at.ge(start)]
    atomic(timeline,path/'regime_timeline_v11.csv')
    patterns=list(found.groupby('pattern')); horizon=max(1,round(86400/step)); rng=np.random.default_rng(42)
    experiment_rows=[]; experiment_selected=[]; experiment_held=[]; overlap=[]
    joint_rows=[]; joint_selected=[]; joint_evidence=[]; joint_misses=[]
    from combined_cycle import run as joint_run
    from exit_entry_experiments import run as run_experiments
    for i,(pattern,formation) in enumerate(patterns):
        check_cancel(); st.write(f"Pattern {i+1}/{len(patterns)}: {pattern} — entry/exit experiments"); formation=formation.reset_index(drop=True).copy(); formation['pattern']=formation.index.astype(str)
        er,es,eh=run_experiments(frame,formation,pattern,step,cuts,horizon,check_cancel); experiment_rows.extend(er); experiment_selected.extend(es); experiment_held.extend(eh)
        st.write("Joint entry, confirmation and exit tests")
        jr,js,je,jm=joint_run(frame,formation,pattern,step,cuts,horizon,f,check_cancel); joint_rows.extend(jr); joint_selected.extend(js); joint_evidence.extend(je); joint_misses.extend(jm)
        raw=simulate_entries(frame,formation,rr=2,buffer=.25,horizon=horizon,nearest=True)
        if raw.empty:
            decisions.append(dict(pattern=pattern,reason="NO_SIMULATED_ENTRIES")); continue
        raw['formation_id']=raw.pattern.astype(int); raw=raw.merge(f,on='signal_at',how='left'); raw['pattern']=pattern
        if "htf_state" in raw:
            st.write("HTF controlled candidate discovery A–D")
            hr,he=compare(raw,cuts,step,split,check_cancel); htf_rows.extend(hr); htf_evidence.extend(he)
            atomic(pd.DataFrame(htf_rows),path/"htf_comparison.csv")
            atomic(pd.concat(htf_evidence,ignore_index=True),path/"htf_trade_evidence.csv")
        st.write("Regime-specific candidate tests")
        rr_rows,rr_evidence=evaluate(raw,cuts,step,flags,split,check_cancel)
        regime_rows.extend(rr_rows); regime_evidence.extend(rr_evidence)
        for side in (1,-1):
            for method in ('Early','Breakout','Retest'):
                q=raw[(raw.side==side)&raw.method.eq(method)].copy(); fl=flags(q,side); names=list(fl); candidates=[]
                for fold,a,b in zip(('train','validation','holdout'),cuts,cuts[1:]):
                    e,au=enforce(split(q,a,b,step)); baseline_trades.append(e.assign(fold=fold)); audits.append(au.assign(pattern=pattern,method=method,fold=fold))
                    if fold!='train': rows.append(dict(version='V1.0',pattern=pattern,side=side,method=method,rule='baseline',fold=fold,**stats(e)))
                rules=[()]+[(x,) for x in names]+list(itertools.combinations(names,2))+list(itertools.combinations(names,3))
                seen_masks=set()
                live=st.empty(); live_bar=st.progress(0.)
                for ri,rule in enumerate(rules):
                    if ri%10==0: 
                        live.write(f"{pattern} | {side} | {method}: {ri+1}/{len(rules)} confirmation combinations")
                        live_bar.progress((ri+1)/len(rules))
                    check_cancel(); mask=fl[list(rule)].all(axis=1) if rule else pd.Series(True,index=q.index); train_mask=mask[q.signal_at<cuts[1]]; signature=np.packbits(train_mask.to_numpy()).tobytes()
                    if signature in seen_masks:
                        decisions.append(dict(pattern=pattern,side=side,method=method,rule='+'.join(rule) or 'baseline',fold='train',reason='REDUNDANT_TRAIN_MASK')); continue
                    seen_masks.add(signature); z=q[mask]; train=enforce(split(z,*cuts[:2],step))[0]; m=stats(train); row=dict(version="V1.0",pattern=pattern,side=side,method=method,rule='+'.join(rule) or 'baseline',fold='train',**m); rows.append(row)
                    reason='TRAIN_TOO_FEW' if m['closed']<20 else 'TRAIN_NONPOSITIVE' if m['net_r']<=0 else 'TRAIN_PASS'
                    decisions.append(dict(pattern=pattern,side=side,method=method,rule=row['rule'],fold='train',reason=reason,closed=m['closed'],net_r=m['net_r']))
                    if reason=='TRAIN_PASS': candidates.append((rank(m),rule))
                live_bar.progress(1.); live.write(f"{method} | {side}: {len(rules)} combinations checked; {len(candidates)} training candidates")
                for _,rule in sorted(candidates,reverse=True)[8:]:
                    decisions.append(dict(pattern=pattern,side=side,method=method,rule='+'.join(rule) or 'baseline',fold='validation',reason='NOT_SHORTLISTED'))
                valid=[]
                for _,rule in sorted(candidates,reverse=True)[:8]:
                    z=q[fl[list(rule)].all(axis=1)] if rule else q; v=enforce(split(z,cuts[1],cuts[2],step))[0]; m=stats(v); 
                    if rule: rows.append(dict(version='V1.0',pattern=pattern,side=side,method=method,rule='+'.join(rule),fold='validation',**m))
                    decisions.append(dict(pattern=pattern,side=side,method=method,rule='+'.join(rule) or 'baseline',fold='validation',reason='VALIDATION_TOO_FEW' if m['closed']<10 else 'VALIDATION_NONPOSITIVE' if m['net_r']<=0 else 'VALIDATION_PASS',closed=m['closed'],net_r=m['net_r']))
                    if m['closed']>=10 and m['net_r']>0: valid.append((rank(m),rule,m))
                if not valid:continue
                priority,rule,m=max(valid,key=lambda x:x[0]); z=q[fl[list(rule)].all(axis=1)] if rule else q
                train=enforce(split(z,cuts[0],cuts[1],step))[0]
                val=split(z,cuts[1],cuts[2],step)
                test=split(z,cuts[2],cuts[3],step)
                if version>=12:
                    mode='similarity' if version==12 else 'logistic'
                    val=val.assign(probability=predict(train,val,cuts[1],step,mode))
                    test=test.assign(probability=predict(train,test,cuts[2],step,mode))
                    options=[]
                    for threshold in (0,.5,.6,.7):
                        vv=val if threshold==0 else val[val.probability>=threshold]
                        mm=stats(enforce(vv)[0])
                        if mm['closed']>=10 and mm['net_r']>0:options.append((rank(mm),threshold))
                    threshold=max(options)[1] if options else 0
                    if threshold:
                        val=val[val.probability>=threshold]
                        test=test[test.probability>=threshold]
                    closed=test[test.net_r.notna()&test.probability.notna()]
                    for bucket,g in closed.groupby(pd.cut(closed.probability,np.linspace(0,1,6),include_lowest=True),observed=True):
                        calibration.append(dict(pattern=pattern,side=side,method=method,bucket=str(bucket),n=len(g),predicted=g.probability.mean(),observed=g.net_r.gt(0).mean()))
                if version>=15:
                    options=[(stats(enforce(val)[0]),None)]+[(stats(enforce(trailing(val,frame,tr))[0]),tr) for tr in (1.,1.5,2.)]
                    eligible=[(m,tr) for m,tr in options if m['closed']>=10 and m['net_r']>0]
                    if eligible:
                        _,tr=max(eligible,key=lambda x:rank(x[0]))
                        if tr is not None:test=split(trailing(test,frame,tr),cuts[2],cuts[3],step)
                e=enforce(test)[0]; result=stats(e);
                coverage.append(dict(pattern=pattern,side=side,method=method,raw_events=len(split(q,cuts[2],cuts[3],step)),accepted=len(e),profitable=int(e.net_r.gt(0).sum())))
                if version>=16:
                    for a,b in zip(np.linspace(cuts[2],cuts[3],5,dtype=int)[:-1],np.linspace(cuts[2],cuts[3],5,dtype=int)[1:]):
                        rolling.append(dict(pattern=pattern,side=side,method=method,start=a,end=b,**stats(enforce(split(test,a,b,step))[0])))
                selected.append(dict(version="V1.0",pattern=pattern,side=side,method=method,rule='+'.join(rule) or 'baseline',validation_score=priority,**result)); held.append(test.assign(priority=priority,rule='+'.join(rule) or 'baseline'))
        progress.progress((i+1)/max(1,len(patterns))); atomic(pd.DataFrame(rows,columns=None if rows else ["version","pattern","side","method","rule","fold","closed","wins","net_r"]),path/'discovery_comparison.csv')
    atomic(pd.DataFrame(regime_rows) if regime_rows else pd.DataFrame(columns=['pattern','regime','fold','decision']),path/'regime_research_v11.csv')
    atomic(pd.concat(regime_evidence,ignore_index=True) if regime_evidence else pd.DataFrame(columns=['pattern','research_regime','net_r']),path/'regime_holdout_trades_v11.csv')
    atomic(pd.DataFrame(decisions,columns=None if decisions else ['pattern','reason']),path/'candidate_decisions.csv')
    atomic(pd.DataFrame(rows).query("rule == 'baseline'") if rows else pd.DataFrame(columns=['pattern','rule','fold','net_r']),path/'baseline_summary.csv')
    bt=pd.concat(baseline_trades,ignore_index=True) if baseline_trades else pd.DataFrame(columns=['trade_id','net_r','status','fold'])
    atomic(bt,path/'baseline_trades.csv')
    atomic(pd.DataFrame(experiment_rows,columns=None if experiment_rows else ['pattern','policy','fold','net_r']),path/'entry_exit_experiments.csv')
    atomic(pd.DataFrame(experiment_selected,columns=None if experiment_selected else ['pattern','policy','fold','net_r']),path/'entry_exit_selected.csv')
    if experiment_held:
        ep=pd.concat(experiment_held,ignore_index=True).assign(priority=0)
        ep=ep.drop(columns=['trade_id'],errors='ignore'); ep=portfolio(ep)
        atomic(ep,path/'entry_exit_portfolio.csv')
    if not bt.empty:
        overlap=bt.groupby(['fold','entry_at','side']).agg(records=('trade_id','size'),patterns=('pattern','nunique'),methods=('method','nunique')).reset_index()
        atomic(overlap[overlap.records>1],path/'overlap_audit.csv')
        sample=pd.DataFrame(experiment_rows)
        if not sample.empty:
            sample=sample[sample.policy.eq('baseline')].copy(); sample['minimum_closed']=sample.fold.map({'train':20,'validation':10}); sample['sample_gap']=(sample.minimum_closed-sample.closed).clip(lower=0)
            atomic(sample,path/'sample_adequacy.csv')
    for name,data in [("joint_comparison",joint_rows),("joint_selected",joint_selected)]:
        atomic(pd.DataFrame(data) if data else pd.DataFrame(columns=["config_id","fold","net_r"]),path/(name+".csv"))
    for name,data in [("joint_trade_evidence",joint_evidence),("joint_missed_opportunities",joint_misses)]:
        atomic(pd.concat(data,ignore_index=True) if data else pd.DataFrame(columns=["config_id","fold","net_r"]),path/(name+".csv"))
    from deep_pattern_research import save as save_deep
    save_deep(path,frame,bt,step,horizon,cuts)
    atomic(bt[bt.net_r.lt(0)],path/'failed_trades.csv')
    atomic(pd.concat(audits,ignore_index=True) if audits else pd.DataFrame(columns=['execution_status']),path/'execution_audit.csv')
    if not (path/"discovery_comparison.csv").exists(): atomic(pd.DataFrame(columns=["pattern","rule","fold","net_r"]),path/"discovery_comparison.csv")
    atomic(pd.DataFrame(selected,columns=None if selected else ['version','pattern','side','method','rule','validation_score','closed','wins','net_r']),path/'selected.csv')
    atomic(pd.DataFrame(calibration,columns=None if calibration else ['pattern','side','method','bucket','n','predicted','observed']),path/'probability_calibration.csv')
    atomic(pd.DataFrame(coverage,columns=None if coverage else ['pattern','side','method','raw_events','accepted','profitable']),path/'signal_coverage.csv')
    atomic(pd.DataFrame(rolling,columns=None if rolling else ['pattern','side','method','start','end','closed','wins','net_r']),path/'rolling_holdout.csv')
    if held:
        allq=pd.concat(held,ignore_index=True); e=portfolio(allq); atomic(e,path/'portfolio_trades.csv'); atomic(pd.DataFrame([stats(e)]),path/'portfolio_summary.csv')
        if version>=10: atomic(pd.DataFrame([dict(regime=k,**stats(g)) for k,g in e.groupby('regime')]),path/'regime_summary.csv')
        if version>=11: atomic(pd.DataFrame([dict(phase=k,**stats(g)) for k,g in e.groupby('phase')]),path/'volatility_summary.csv')
        if version>=16:
            x=e.net_r.dropna().to_numpy(); sims=[]
            if len(x):
                for _ in range(500):
                    starts=rng.integers(0,len(x),size=(len(x)+9)//10); sample=x[(starts[:,None]+np.arange(10))%len(x)].ravel()[:len(x)]; eq=np.r_[0,np.cumsum(sample)]; sims.append({'net_r':eq[-1],'drawdown_r':max(np.maximum.accumulate(eq)-eq)})
            atomic(pd.DataFrame(sims),path/'bootstrap.csv')
        st.dataframe(pd.DataFrame([stats(e)]))
    from stage_reports import save,button
    from unified_reports import evaluate_stage
    # Existing discovery engine executes an integrated search; expose actual outputs, not fictitious independent stages.
    groups=[(1,'Baseline research',['baseline_summary.csv','baseline_trades.csv','execution_audit.csv','failed_trades.csv','entry_exit_experiments.csv','entry_exit_selected.csv','entry_exit_portfolio.csv','overlap_audit.csv','sample_adequacy.csv']), (21,'Discovery subset search',['discovery_comparison.csv','candidate_decisions.csv','joint_comparison.csv','joint_selected.csv','joint_trade_evidence.csv','joint_missed_opportunities.csv']), (26,'Selected signal coverage',['signal_coverage.csv','selected.csv']), (28,'Probability calibration',['probability_calibration.csv']), (32,'Holdout slices and bootstrap',['rolling_holdout.csv','bootstrap.csv']), (35,'Portfolio holdout',['portfolio_summary.csv','portfolio_trades.csv','regime_summary.csv','volatility_summary.csv'])]
    for stage,label,names in groups:
        applicable=stage in (1,21,26,35) or (stage==28 and version>=12) or (stage==32 and version>=16)
        files=[path/n for n in names if (path/n).exists()] if applicable else []
        populated=False
        for p in files:
            try: populated=populated or not pd.read_csv(p).empty
            except pd.errors.EmptyDataError: pass
        evaluation=evaluate_stage(path,stage,label,files)
        files.append(evaluation)
        m=save(path,stage,label,('Completed' if populated else 'No qualifying candidates') if applicable else 'Not applicable',files)
        if applicable: button(path,m,f'discovery_{version}_{tf}_{stage}')
    st.dataframe(pd.DataFrame(selected)); st.caption('Experimental subset search; V12 similarity, V13 probability filtering, V15 trailing experiments and V16 fixed holdout slices are experimental; not rolling refits. Holdout is not fresh if reused across versions. No live approval.')
    return True
