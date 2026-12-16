"""V8 Lab bounded staged multi-timeframe research, with frozen final holdout."""
import hashlib,json,time,gc
from pathlib import Path
import numpy as np
import pandas as pd
from local_geometry_entries import simulate_entries,swing_structure_context
from research_versions.v39_multi import stats
from trade_execution_policy import enforce

def run(frame,found,step,start,end,tf,report_dir,check_cancel,stage_override=None,aux=None):
    import streamlit as st
    path=Path(report_dir); path.mkdir(parents=True,exist_ok=True)
    frame=frame[frame.timestamp+step<=end].reset_index(drop=True)
    from research_versions.v8_data import audit, features
    quality=audit(frame,step)
    (path/"v8_data_audit.json").write_text(json.dumps(quality))
    if not quality["ok"]: st.error("Data integrity failed"); return False
    digest=hashlib.sha256(pd.util.hash_pandas_object(frame,index=False).values.tobytes()+Path(__file__).read_bytes()).hexdigest()
    # Chronological 60/20/20; last segment never used for selection.
    cuts=[int(start+(end-start)*p) for p in (0,.6,.8,1)]
    cuts[-1]=int(end)
    if len(frame)<100 or cuts[1]-start<100*step:
        st.warning('Insufficient candle history for staged research'); return False
    from local_price_action import MODELS
    scope_file=next((x/'research_scope.json' for x in path.parents if (x/'research_scope.json').exists()),path/'research_scope.json')
    scope=json.loads(scope_file.read_text()) if scope_file.exists() else {}
    stage=int(stage_override or scope.get('lab_stage',6))
    requested=scope.get('pattern','All Patterns')
    universe=list(dict.fromkeys(v[0] for v in MODELS.values())) if requested=='All Patterns' else [requested]
    counts=found.pattern.value_counts()
    pd.DataFrame([dict(pattern=p,timeframe=tf,count=int(counts.get(p,0))) for p in universe]).to_csv(path/'v8lab_coverage_comparison.csv',index=False)
    from research_versions.v61_quality import prepare
    started=time.monotonic()
    phase=st.empty(); detail=st.empty(); phase_bar=st.progress(0.)
    last_update=[0.]
    def report(label,n,total,force=False):
        check_cancel()
        now=time.monotonic()
        if force or now-last_update[0]>=0.5:
            phase.write(f'{tf} | {label} | elapsed {now-started:.0f}s')
            detail.write(f'{n:,} / {total:,}')
            phase_bar.progress(min(1.,n/max(1,total)))
            last_update[0]=now
    report('Pattern quality preparation',0,len(found),True)
    f,evidence=prepare(frame,found,check_cancel,lambda n,total: report('Pattern quality preparation',n,total))
    if f.empty: st.warning('No eligible formations'); return False
    # Bounded prefix replay: detection fields only, not forward outcomes.
    from local_pattern_geometry import scan_geometry
    checks=[]
    sample=found.sort_values('detected_at').iloc[np.unique(np.linspace(0,len(found)-1,min(8,len(found)),dtype=int))]
    for audit_index,(_,row) in enumerate(sample.iterrows()):
        check_cancel()
        i=int(frame.timestamp.searchsorted(row.detected_at))
        report(f'Prefix audit {audit_index+1}/{len(sample)}',0,i+1,True)
        replay=scan_geometry(frame.iloc[:i+1],progress=lambda n,total: report(f'Prefix audit {audit_index+1}/{len(sample)}',n,total))
        match=replay[(replay.pattern==row.pattern)&(replay.detected_at==row.detected_at)]
        match=match[match.swing_indices.map(lambda x:list(x)==list(row.swing_indices))]
        ok=not match.empty and all(np.isclose(float(match.iloc[0][k]),float(row[k]),equal_nan=True) for k in ('boundary_upper','boundary_lower','upper_slope','lower_slope'))
        checks.append(dict(pattern=row.pattern,detected_at=row.detected_at,prefix_match=bool(ok)))
    pd.DataFrame(checks).to_csv(path/'v8lab_prefix_audit.csv',index=False)
    if not all(x['prefix_match'] for x in checks):
        st.error('Prefix audit mismatch; optimization blocked.')
        return False
    evidence.to_csv(path/'v8lab_geometry_evidence.csv',index=False)
    evidence.groupby('pattern')[['quality_loose','quality_strict','overlap_online']].agg(['sum','count']).to_csv(path/'v8lab_geometry_audit.csv')
    del evidence,replay,match,sample
    gc.collect()
    f=f.reset_index(drop=True)
    meta=f.reindex(columns=['quality_loose','quality_strict','overlap_online','event_override']).copy()
    meta['formation_id']=meta.index
    meta['event_override']=meta.event_override.fillna('')
    pattern_indices=f.groupby('pattern',sort=False).indices
    patterns=sorted(pattern_indices)
    f['pattern']=f.index.astype(str)
    report('Preparing candle features',0,len(frame),True)
    o,h,l,c=[frame[k].astype(float) for k in ('open','high','low','close')]
    atr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1).rolling(14).mean()
    v=frame.volume.astype(float) if 'volume' in frame else pd.Series(np.nan,index=frame.index)
    feat=pd.DataFrame({'signal_at':frame.timestamp,'rvol':v/v.shift().rolling(20).median().replace(0,np.nan),'momentum':(c-c.shift(3))/atr,'body':(c-o)/atr,'regime':swing_structure_context(frame).swing_structure.to_numpy()})
    delta=c.diff()
    gain=delta.clip(lower=0).rolling(14).mean()
    loss=(-delta.clip(upper=0)).rolling(14).mean()
    feat['rsi']=(100-100/(1+gain/loss.replace(0,np.nan))).where(loss.ne(0),100)
    feat['wick_buy']=(np.minimum(o,c)-l)/(h-l).replace(0,np.nan)
    feat['wick_sell']=(h-np.maximum(o,c))/(h-l).replace(0,np.nan)
    feat['body_ratio']=(c-o).abs()/(h-l).replace(0,np.nan)
    for n in (9,20,50,100,200):
        ema=c.ewm(span=n,adjust=False,min_periods=n).mean()
        feat[f'ema{n}']=ema
        feat[f'ema{n}_distance']=(c-ema)/atr
        feat[f'ema{n}_slope']=(ema-ema.shift(3))/atr
    feat['rsi']=feat.rsi.mask((gain==0)&(loss==0),50)
    feat['rsi_change']=feat.rsi.diff(3)
    feat['macd']=c.ewm(span=12,adjust=False,min_periods=12).mean()-c.ewm(span=26,adjust=False,min_periods=26).mean()
    feat['macd_hist']=feat.macd-feat.macd.ewm(span=9,adjust=False,min_periods=9).mean()
    feat['atr']=atr
    feat['signal_close']=c
    feat['signal_volume']=v
    feat['trend_regime']=np.select([(feat.ema50_distance>0)&(feat.ema50_slope>0),(feat.ema50_distance<0)&(feat.ema50_slope<0)],['BULL','BEAR'],default='MIXED')
    up=h.diff(); down=-l.diff()
    tr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
    smooth=tr.ewm(alpha=1/14,adjust=False,min_periods=14).mean()
    feat['di_plus']=100*up.where((up>down)&(up>0),0).ewm(alpha=1/14,adjust=False,min_periods=14).mean()/smooth
    feat['di_minus']=100*down.where((down>up)&(down>0),0).ewm(alpha=1/14,adjust=False,min_periods=14).mean()/smooth
    feat['adx']=(100*(feat.di_plus-feat.di_minus).abs()/(feat.di_plus+feat.di_minus).replace(0,np.nan)).ewm(alpha=1/14,adjust=False,min_periods=14).mean()
    feat['market_regime']=np.select([(feat.adx>=20)&(feat.ema50_slope>0)&(feat.ema50_distance>0),(feat.adx>=20)&(feat.ema50_slope<0)&(feat.ema50_distance<0)],['BULL','BEAR'],default='MIXED')
    feat['prior_high']=h.shift().rolling(20).max()
    feat['prior_low']=l.shift().rolling(20).min()
    feat['sweep_buy']=(l<feat.prior_low)&(c>feat.prior_low)
    feat['sweep_sell']=(h>feat.prior_high)&(c<feat.prior_high)
    feat['volatility_ratio']=atr/atr.shift().rolling(50).median()
    feat['rsi']=feat.rsi.where(gain.notna()&loss.notna())
    feat=feat.merge(features(frame),on="signal_at",validate="one_to_one")
    if aux is not None:
        feat=feat.merge(aux,on="signal_at",how="left",validate="one_to_one")
    else:
        for col in ("ltf_momentum","footprint_ratio","footprint_imbalance"): feat[col]=np.nan
    digest=hashlib.sha256((digest+str(pd.util.hash_pandas_object(feat,index=False).sum())).encode()).hexdigest()
    def confirmations(q,side):
        return pd.DataFrame({'ema':(side*q.ema50_distance>0)&(side*q.ema50_slope>0),'rsi':side*(q.rsi-50)>0,'volume':q.rvol>=1.25,'macd':side*q.macd_hist>0,'structure':q.regime.eq('BULL' if side==1 else 'BEAR'),'adx':(q.adx>=20)&(side*(q.di_plus-q.di_minus)>0),'sweep':q['sweep_buy' if side==1 else 'sweep_sell'].eq(True),'momentum':side*q.momentum>0,'rejection':q['wick_buy' if side==1 else 'wick_sell']>=.4},index=q.index)
    def score(q,side):
        return (15*(side*q.ema50_distance>0).astype(int)+10*(side*q.ema50_slope>0).astype(int)+15*q.regime.eq('BULL' if side==1 else 'BEAR').astype(int)+10*(q.rvol>=1.25).astype(int)+10*(side*(q.rsi-50)>0).astype(int)+10*(side*q.macd_hist>0).astype(int)+10*(side*q.momentum>0).astype(int)+10*(side*q.body>=.5).astype(int)+10*(q.geometry_score>=75).astype(int))
    rows=[]; winners=[]; diagnostics=[]; cache={}; progress=st.progress(0.); status=st.empty(); latest_group=st.empty()
    durations={'1M':(15,60,120),'5M':(60,360,720),'15M':(240,1440,2880),'30M':(480,1440,4320),'1H':(1440,4320,10080),'4H':(4320,10080,30240),'6H':(4320,14400,43200),'12H':(10080,30240,64800),'1D':(20160,43200,129600),'1W':(40320,120960,262080)}
    horizons=sorted(set(max(1,round(x*60/step)) for x in durations[tf]))
    primary=horizons[len(horizons)//2]
    groups=[(p,s) for p in patterns for s in (1,-1)]
    def atomic(p,data):
        tmp=p.with_suffix('.tmp'); tmp.write_text(data,encoding='utf-8'); tmp.replace(p)
    def flush():
        atomic(path/f'v8lab_stage_{stage}_comparison.csv',pd.DataFrame(rows).drop_duplicates('configuration_id').to_csv(index=False))
        atomic(path/f'v8lab_stage_{stage}_selected.csv',pd.DataFrame(winners).to_csv(index=False))
        atomic(path/'v8lab_comparison.csv',pd.DataFrame(rows).to_csv(index=False))
        atomic(path/'v8lab_selected.csv',pd.DataFrame(winners).to_csv(index=False))
    def raw_for(p,buffer,rr,horizon):
        key=(p,buffer,rr,horizon)
        if key not in cache:
            check_cancel()
            cache.clear()
            gc.collect()
            subset=f.iloc[pattern_indices[p]]
            q=simulate_entries(frame,subset,buffer=buffer,rr=rr,horizon=(len(frame)+1 if horizon==0 else horizon),nearest=True,progress=lambda n,total: report(f'{p} | trade simulation | ATR {buffer} RR {rr} horizon {horizon}',n,total))
            q['formation_id']=q.pattern.astype(int)
            q=q.merge(meta,on='formation_id',how='left')
            q=q[(q.event_override.eq(''))|((q.event_override.eq('Early'))&q.method.eq('Early'))|((q.event_override.str.startswith('Delayed'))&q.method.eq('Breakout'))].copy()
            q.loc[q.event_override.str.startswith('Delayed'),'method']=q.event_override
            q=q.merge(feat,on='signal_at',how='left',validate='many_to_one')
            del subset
            cache[key]=q
        return cache[key]
    fingerprints={}
    def evaluate(p,side,cfg,fold):
        method,rule,buffer,rr,horizon=cfg
        status.write(f'Stage {stage} | {tf} | {p} | {"BUY" if side==1 else "SELL"} | {["training","validation","holdout"][fold]} | {method} / {rule} | evaluated {len(rows):,} configurations')
        a,b=cuts[fold:fold+2]
        ident=hashlib.sha256(json.dumps([digest,p,side,cfg,fold,a,b,tf]).encode()).hexdigest()[:24]
        cp=path/'checkpoints'/ident; cp.mkdir(parents=True,exist_ok=True)
        saved=cp/'summary.json'
        if saved.exists() and (cp/'trades.csv').exists():
            row=json.loads(saved.read_text()); fingerprints.setdefault((p,side,fold,row['trade_signature']),ident); rows.append(row); return row
        q=raw_for(p,buffer,rr,horizon)
        q=q[(q.side==side)&q.method.eq(method)&(q.signal_at>=a)&(q.entry_at>=a)&(q.entry_at<b)].copy()
        initial=len(q)
        q['confirmation_score']=score(q,side)
        flags=confirmations(q,side)
        for name in flags: q['confirm_'+name]=flags[name]
        if rule.startswith('and:'): q=q[flags[rule.split(':')[1].split('+')].all(axis=1)]
        elif rule.startswith('or:'): q=q[flags[rule.split(':')[1].split('+')].any(axis=1)]
        elif rule.startswith('nof:'): q=q[flags.sum(axis=1)>=int(rule.split(':')[1])]
        elif rule.startswith('context:'):
            regime,combo=rule.split(':')[1:]
            q=q[q.market_regime.eq(regime)&flags[combo.split('+')].all(axis=1)]
        elif rule.startswith('score:'): q=q[q.confirmation_score>=int(rule.split(':')[1])]
        elif rule=='adx trend': q=q[(q.adx>=20)&(side*(q.di_plus-q.di_minus)>0)]
        elif rule.startswith('regime:'): q=q[q.market_regime.eq(rule.split(':')[1])]
        elif rule=='vwap daily': q=q[side*(q.signal_close-q.daily_vwap_proxy)>0]
        elif rule=='ltf aligned': q=q[side*q.ltf_momentum>0]
        elif rule=='footprint aligned': q=q[(side*q.footprint_ratio>0)&(side*q.footprint_imbalance>0)]
        elif rule=='full confluence': q=q[(side*q.footprint_ratio>0)&(side*q.ltf_momentum>0)&(side*q.delta_ratio>0)&(side*q.daily_cvd>0)&(side*q.macd_hist>0)]
        elif rule=='delta aligned': q=q[side*q.delta_ratio>0]
        elif rule=='cvd aligned': q=q[side*q.daily_cvd>0]
        elif rule=='flow combined': q=q[(side*q.delta_ratio>0)&(side*q.daily_cvd>0)&(side*(q.signal_close-q.daily_vwap_proxy)>0)]
        elif rule=='ema50': q=q[(side*q.ema50_distance>0)&(side*q.ema50_slope>0)]
        elif rule=='ema200': q=q[side*q.ema200_distance>0]
        elif rule=='rsi rising': q=q[side*q.rsi_change>0]
        elif rule=='macd aligned': q=q[side*q.macd_hist>0]
        elif rule=='ema50 volume': q=q[(side*q.ema50_distance>0)&(side*q.ema50_slope>0)&(q.rvol>=1.5)]
        elif rule=='ema50 structure': q=q[(side*q.ema50_distance>0)&(side*q.ema50_slope>0)&q.regime.eq('BULL' if side==1 else 'BEAR')]
        elif rule=='volume': q=q[q.rvol.ge(1.5)]
        elif rule=='momentum': q=q[(side*q.momentum>=.5)&(side*q.body>=.7)]
        elif rule=='aligned': q=q[q.regime.eq('BULL' if side==1 else 'BEAR')]
        elif rule=='mixed': q=q[q.regime.eq('MIXED')]
        elif rule=='geometry': q=q[q.geometry_score.ge(75)]
        elif rule=='quality loose': q=q[q.quality_loose & ~q.overlap_online]
        elif rule=='quality strict': q=q[q.quality_strict & ~q.overlap_online]
        elif rule=='quality momentum': q=q[q.quality_loose & ~q.overlap_online & q.rvol.ge(1.5) & (side*q.momentum>=.5) & (side*q.body>=.7)]
        elif rule.startswith('rvol:'): q=q[q.rvol.ge(float(rule.split(':')[1]))]
        elif rule.startswith('body:'): q=q[side*q.body>=float(rule.split(':')[1])]
        elif rule=='rsi momentum': q=q[(side*(q.rsi-50))>=5]
        elif rule=='volume aligned': q=q[q.rvol.ge(1.5)&q.regime.eq('BULL' if side==1 else 'BEAR')]
        elif rule=='momentum aligned': q=q[(side*q.momentum>=.5)&(side*q.body>=.7)&q.regime.eq('BULL' if side==1 else 'BEAR')]
        elif rule.startswith('rsi:'): q=q[side*(q.rsi-50)>=float(rule.split(':')[1])]
        elif rule.startswith('wick:'): q=q[q['wick_buy' if side==1 else 'wick_sell']>=float(rule.split(':')[1])]
        elif rule.startswith('ratio:'): q=q[(q.body_ratio>=float(rule.split(':')[1]))&(side*q.body>0)]
        elif rule.startswith('combo:'):
            rv,body=map(float,rule.split(':')[1:])
            q=q[(q.rvol>=rv)&(side*q.body>=body)]
        # Boundary-crossing trades are unresolved, not forced wins/losses.
        q.loc[q.exit_at+step>b,'status']='CENSORED'
        q.loc[q.status.eq('CENSORED'),'net_r']=np.nan
        filtered=len(q)
        q=q.sort_values(['entry_at','signal_at','formation_id']).drop_duplicates(['entry_at','side'])
        deduplicated=len(q)
        e,_=enforce(q)
        e['outcome']=np.select([e.status.eq('CENSORED'),e.net_r.gt(0),e.net_r.lt(0)],['OPEN','WIN','LOSS'],default='FLAT')
        e['entry_reason']=method+' | rule: '+rule
        e['potential_conflicts']=e.apply(lambda x:'; '.join(label for label,flag in [('EMA50 opposing',side*x.ema50_distance<0),('EMA50 slope opposing',side*x.ema50_slope<0),('RVOL below 1',x.rvol<1),('RSI momentum opposing',side*x.rsi_change<0),('MACD opposing',side*x.macd_hist<0),('Structure opposing',x.regime==('BEAR' if side==1 else 'BULL'))] if flag),axis=1) if len(e) else pd.Series(dtype=str)
        m=stats(e)
        cols=['entry_at','exit_at','side','entry','sl','tp','exit_price','status','net_r']
        signature=hashlib.sha256(e[cols].to_csv(index=False).encode()).hexdigest()
        equivalent=fingerprints.setdefault((p,side,fold,signature),ident)
        row=dict(configuration_id=ident,trade_signature=signature,equivalent_to=equivalent,pattern=p,side='BUY' if side==1 else 'SELL',timeframe=tf,method=method,rule=rule,buffer_atr=buffer,rr=rr,horizon=horizon,holding_hours=horizon*step/3600 if horizon else None,stage=['training','validation','holdout'][fold],start=a,end=b,raw_signals=initial,filter_rejected=initial-filtered,duplicate_rejected=filtered-deduplicated,execution_rejected=deduplicated-len(e),eligible=len(q),open_count=int(e.status.eq('CENSORED').sum()),**m)
        atomic(cp/'trades.csv',e.to_csv(index=False))
        atomic(saved,json.dumps(row,default=lambda x:x.item() if hasattr(x,'item') else str(x)))
        rows.append(row); return row
    def unique(items):
        seen=set(); out=[]
        for r in sorted(items,key=rank,reverse=True):
            key=r.get('trade_signature',r['configuration_id'])
            if key not in seen: seen.add(key); out.append(r)
        return out
    def rank(row):
        n=max(1,row['closed']); p=row['wins']/n; z=1.96
        lower=(p+z*z/(2*n)-z*np.sqrt(p*(1-p)/n+z*z/(4*n*n)))/(1+z*z/n)
        return (lower,p,row['closed'])
    def viable(row,n):
        return row['closed']>=n and row['wins']/max(1,row['closed'])>=.5
    def cfg_of(r): return (r['method'],r['rule'],r['buffer_atr'],r['rr'],r['horizon'])
    for k,(p,side) in enumerate(groups):
        check_cancel(); status.write(f'{p} | {"BUY" if side==1 else "SELL"} | {tf}')
        base=[(m,r,.25,2.,primary) for m in ('Early','Breakout','Strong Breakout','Retest','Strong Retest','Delayed 1','Delayed 3') for r in ('none','volume','momentum','aligned','mixed','geometry','quality loose','quality strict','quality momentum','rvol:1.0','rvol:1.25','rvol:2.0','rvol:2.5','body:0.5','body:0.75','body:1.0','body:1.5','rsi momentum','volume aligned','momentum aligned')]
        if stage==1: base=[cfg for cfg in base if cfg[1]=='none']
        train=[]
        for base_index,cfg in enumerate(base):
            report(f'{p} | baseline configuration',base_index,len(base),True)
            check_cancel(); train.append(evaluate(p,side,cfg,0))
        # Refine only methods with evidence; retain original configurations.
        seeds=unique([r for r in train if r['closed']>=10])[:4]
        methods=list(dict.fromkeys(r['method'] for r in seeds))
        extra_rules=['rvol:'+str(x/4) for x in range(4,13)]+['body:'+str(x) for x in (.25,.6,.85,1.25)]+['rsi:'+str(x) for x in (0,5,10,15)]+['wick:'+str(x) for x in (.3,.4,.5,.6)]+['ratio:'+str(x) for x in (.4,.6,.8)]+['combo:'+str(v)+':'+str(b) for v in (1.25,1.5,2.) for b in (.5,.75,1.)]
        extra_rules+=['vwap daily']+(['delta aligned','cvd aligned','flow combined'] if feat.delta.notna().any() else [])
        extra_rules += [r for r,col in [('ltf aligned','ltf_momentum'),('footprint aligned','footprint_ratio')] if feat[col].notna().any()]
        if all(feat[col].notna().any() for col in ('ltf_momentum','footprint_ratio','delta_ratio')): extra_rules.append('full confluence')
        extra=list(dict.fromkeys((m,r,.25,2.,primary) for m in methods for r in extra_rules if (m,r,.25,2.,primary) not in base))
        for i,cfg in enumerate(extra if stage>=2 else []):
            report(f'{p} | targeted refinement',i,len(extra),True)
            train.append(evaluate(p,side,cfg,0))
        # Learn only from training baseline outcomes; even small samples get diagnostics.
        for seed in (unique([r for r in train if r['rule']=='none' and r['closed']>0])[:4] if stage>=2 else []):
            ledger=pd.read_csv(path/'checkpoints'/seed['configuration_id']/'trades.csv')
            tests={'ema50':(side*ledger.ema50_distance>0)&(side*ledger.ema50_slope>0),'ema200':side*ledger.ema200_distance>0,'rsi rising':side*ledger.rsi_change>0,'macd aligned':side*ledger.macd_hist>0,'ema50 volume':(side*ledger.ema50_distance>0)&(side*ledger.ema50_slope>0)&(ledger.rvol>=1.5),'ema50 structure':(side*ledger.ema50_distance>0)&(side*ledger.ema50_slope>0)&ledger.regime.eq('BULL' if side==1 else 'BEAR')}
            for rule,mask in tests.items():
                check_cancel()
                win=ledger.outcome.eq('WIN'); lose=ledger.outcome.eq('LOSS')
                kept_w=int((mask&win).sum()); kept_l=int((mask&lose).sum())
                candidate=evaluate(p,side,(seed['method'],rule,.25,2.,primary),0)
                train.append(candidate)
                diagnostics.append(dict(pattern=p,side=seed['side'],timeframe=tf,method=seed['method'],baseline_id=seed['configuration_id'],candidate_id=candidate['configuration_id'],rule=rule,baseline_wins=int(win.sum()),baseline_losses=int(lose.sum()),baseline_wins_retained=kept_w,baseline_losses_retained=kept_l,baseline_closed=seed['closed'],candidate_closed=candidate['closed'],baseline_win_rate=100*seed['wins']/max(1,seed['closed']),candidate_win_rate=100*candidate['wins']/max(1,candidate['closed']),baseline_net_r=seed['net_r'],candidate_net_r=candidate['net_r']))
        atomic(path/'v8lab_learning_comparison.csv',pd.DataFrame(diagnostics).to_csv(index=False))
        for seed in (unique([r for r in train if r['rule']=='none' and r['closed']>0])[:4] if stage>=2 else []):
            ledger=pd.read_csv(path/'checkpoints'/seed['configuration_id']/'trades.csv')
            for rule in ['score:50','score:60','score:70','score:80','adx trend','regime:BULL','regime:BEAR','regime:MIXED']:
                check_cancel()
                candidate=evaluate(p,side,(seed['method'],rule,.25,2.,primary),0)
                train.append(candidate)
                actual=pd.read_csv(path/'checkpoints'/candidate['configuration_id']/'trades.csv')
                keys=['entry_at','side','entry','sl','tp']
                old=ledger[ledger.outcome.eq('WIN')][keys].drop_duplicates()
                new=actual[actual.outcome.eq('WIN')][keys].drop_duplicates()
                # Empty CSV ledgers infer object dtype; there are no wins to retain.
                if old.empty or new.empty:
                    retained=0
                else:
                    old=old.apply(pd.to_numeric,errors='raise').drop_duplicates()
                    new=new.apply(pd.to_numeric,errors='raise').drop_duplicates()
                    retained=len(old.merge(new,on=keys,validate='one_to_one'))
                diagnostics.append(dict(pattern=p,side=seed['side'],timeframe=tf,method=seed['method'],rule=rule,baseline_id=seed['configuration_id'],candidate_id=candidate['configuration_id'],baseline_closed=seed['closed'],candidate_closed=candidate['closed'],baseline_wins=seed['wins'],baseline_wins_retained=retained,winning_trade_retention=retained/max(1,seed['wins']),new_wins=len(new)-retained,baseline_win_rate=100*seed['wins']/max(1,seed['closed']),candidate_win_rate=100*candidate['wins']/max(1,candidate['closed']),baseline_net_r=seed['net_r'],candidate_net_r=candidate['net_r']))
            ledger.assign(pattern_name=p,configuration_id=seed['configuration_id']).to_csv(path/f"v8lab_trade_audit_{seed['configuration_id']}.csv",index=False)
        atomic(path/'v8lab_learning_comparison.csv',pd.DataFrame(diagnostics).to_csv(index=False))
        from itertools import combinations
        if stage>=3:
            mapping={'ema50':'ema','ema200':'ema','rsi rising':'rsi','rsi momentum':'rsi','macd aligned':'macd','volume':'volume','aligned':'structure','adx trend':'adx','momentum':'momentum'}
            for seed in unique([r for r in train if r['rule']=='none' and r['closed']>0])[:3]:
                ledger=pd.read_csv(path/'checkpoints'/seed['configuration_id']/'trades.csv')
                evidence_scores=[]
                for name in ('ema','rsi','volume','macd','structure','adx','sweep','momentum','rejection'):
                    mask=ledger['confirm_'+name].eq(True)
                    closed=ledger.outcome.isin(['WIN','LOSS','FLAT'])
                    n=int((mask&closed).sum())
                    wins=int((mask&ledger.outcome.eq('WIN')).sum())
                    losses=int((mask&ledger.outcome.eq('LOSS')).sum())
                    # Shrink small samples toward the baseline, not a perfect win rate.
                    prior=seed['wins']/max(1,seed['closed'])
                    evidence_scores.append(((wins+5*prior)/(n+5),n,name))
                preferred=[x[2] for x in sorted(evidence_scores,reverse=True)[:5]]
                pairs=['+'.join(pair) for pair in combinations(preferred,2)]
                combos=['and:'+x for x in pairs]+['or:'+x for x in pairs]+['nof:'+str(n) for n in (2,3,4,5,6)]
                for rule in combos:
                    check_cancel(); train.append(evaluate(p,side,(seed['method'],rule,.25,2.,primary),0))
        if stage>=4:
            for seed in unique([r for r in train if r['closed']>=5])[:3]:
                for method in ('Early','Breakout','Retest','Delayed 1','Delayed 3'):
                    check_cancel(); train.append(evaluate(p,side,(method,seed['rule'],.25,2.,primary),0))
                for regime in ('BULL','BEAR','MIXED'):
                    for combo in ('ema+volume','sweep+rejection','macd+structure'):
                        check_cancel(); train.append(evaluate(p,side,(seed['method'],'context:'+regime+':'+combo,.25,2.,primary),0))
        if stage>=5:
            for seed in unique([r for r in train if r['closed']>=10 and r['net_r']>0])[:3]:
                for buffer,rr,horizon in [(b,r,primary) for b in (.1,.25,.5) for r in (1.5,2.,3.)]+[(.25,2.,h) for h in horizons]:
                    check_cancel(); train.append(evaluate(p,side,(seed['method'],seed['rule'],buffer,rr,horizon),0))
        candidates=unique([r for r in train if viable(r,20)])[:5] if stage>=6 else []
        valid=[]
        for r in candidates:
            check_cancel(); valid.append(evaluate(p,side,cfg_of(r),1))
        qualified=[r for r in valid if viable(r,20)]
        if qualified:
            chosen=max(qualified,key=rank)
            final=evaluate(p,side,cfg_of(chosen),2)
            state='Passed holdout screen' if viable(final,50) else 'Insufficient sample' if final['closed']<50 else 'Rejected holdout'
            winners.append(dict(final,decision=state))
        else:
            winners.append(dict(pattern=p,side='BUY' if side==1 else 'SELL',timeframe=tf,decision='Insufficient sample' if max(r['closed'] for r in train)<20 else 'Rejected screening'))
        # Preserve matched configuration validation results, not only best-of-stage summaries.
        for vr in valid:
            tr=next(r for r in train if cfg_of(r)==cfg_of(vr))
            vr['matched_training_id']=tr['configuration_id']
            vr['matched_training_win_rate']=100*tr['wins']/max(1,tr['closed'])
            vr['matched_validation_win_rate']=100*vr['wins']/max(1,vr['closed'])
        best_train=max([r for r in train if r['closed']>=20] or train,key=rank)
        best_valid=chosen if qualified else max(valid,key=rank) if valid else {}
        baseline=next(r for r in train if r['method']==best_train['method'] and r['rule']=='none')
        winners[-1].update(baseline_training_win_rate=100*baseline['wins']/max(1,baseline['closed']),best_training_win_rate=100*best_train['wins']/max(1,best_train['closed']),best_validation_win_rate=100*best_valid.get('wins',0)/max(1,best_valid.get('closed',0)),training_candidates=len(candidates),validation_candidates=len(valid),validation_passed=len(qualified),best_training_id=best_train['configuration_id'],best_training_net_r=best_train['net_r'],best_training_closed=best_train['closed'],best_training_pf=best_train['profit_factor'],best_validation_id=best_valid.get('configuration_id'),best_validation_net_r=best_valid.get('net_r'),best_validation_closed=best_valid.get('closed'),best_validation_pf=best_valid.get('profit_factor'),reason=('Holdout evaluated' if qualified else 'No training candidate met 20 trades and 50% win rate' if not candidates else 'No shortlisted candidate met validation thresholds'))
        if candidates and not qualified:
            winners[-1]['decision']='Insufficient validation sample' if max(r['closed'] for r in valid)<20 else 'Rejected validation'
        if winners[-1]['decision']=='Insufficient sample':
            best=max(train,key=lambda r:(r['closed'],r['net_r']))
            winners[-1].update(max_closed=best['closed'],observed_net_r=best['net_r'])
        if stage<6: winners[-1]['decision']='Research stage '+str(stage)+' complete; validation pending'
        if not best_valid: winners[-1]['best_validation_win_rate']=None
        # Export every baseline, including low-sample groups.
        for seed in [r for r in train if r['rule']=='none']:
            ledger=pd.read_csv(path/'checkpoints'/seed['configuration_id']/'trades.csv')
            ledger.assign(pattern_name=p,configuration_id=seed['configuration_id']).to_csv(path/f"v8lab_trade_audit_{seed['configuration_id']}.csv",index=False)
        flush(); progress.progress((k+1)/len(groups))
        report(f'Completed pattern-direction groups',k+1,len(groups),True)
        latest_group.dataframe(pd.DataFrame(winners[-1:]),hide_index=True)
        # Keep at most one pattern's simulation cache in memory.
        if k+1==len(groups) or groups[k+1][0]!=p:
            cache.clear()
            gc.collect()
    for p in universe:
        if p not in patterns:
            for side in ('BUY','SELL'): winners.append(dict(pattern=p,side=side,timeframe=tf,decision='No eligible formations',max_closed=0))
    flush()
    cache.clear()
    latest_group.empty()
    st.dataframe(pd.DataFrame(winners),hide_index=True)
    st.download_button('Download V8 Lab selected configurations',pd.DataFrame(winners).to_csv(index=False),'v8lab_selected.csv',key='v8lab_'+tf+'_'+str(stage))
    st.caption('Bounded sequential pilot. 60/20/20 chronological splits, independent positions per split. Final holdout is only genuinely unseen if never previously inspected. Screening is not live approval. No forced profitability.')

    return True
