import pandas as pd
import numpy as np
from phase3085 import execute as recognize
from phase305 import signals
from phase3069_replay import replay
from phase3067 import aggregate, features
from phase3089_behavior import behavior, diagnose, alternative_audit
from phase30810_recovery import missed_report
from phase30811_diagnostics import support_room, post_exit
from phase30812_recognition import recover
from phase30813_audit import pf, reports

def utc_ns(value):
    return pd.Timestamp(value).tz_localize('UTC').as_unit('ns') if pd.Timestamp(value).tzinfo is None else pd.Timestamp(value).tz_convert('UTC').as_unit('ns')

def minute_path(m,b,t,j,finish):
    t=utc_ns(t)
    stop=utc_ns(b.index[finish])+pd.Timedelta(minutes=15)
    path=m.iloc[m.index.searchsorted(t):m.index.searchsorted(stop)]
    expected=pd.date_range(t,periods=(finish-j+1)*15,freq='min').as_unit('ns')
    return path, expected

def run(data,start,end,folder='',progress=lambda n,t,label:None):
    start,end=utc_ns(start),utc_ns(end)
    rec=recognize(data,start,end,progress); p=rec['patterns']; b=rec['candles'].set_index('time'); b.index=pd.DatetimeIndex(pd.to_datetime(b.index,utc=True)).as_unit('ns')-pd.Timedelta(minutes=15)
    m=data[['timestamp','open','high','low','close','volume']].copy(); m.index=pd.to_datetime(m.pop('timestamp'),unit='s',utc=True); m.index=m.index.as_unit('ns'); m=m.sort_index()
    if not m.index.is_unique: raise ValueError('Duplicate source candles')
    b['volume']=m.volume.resample('15min').sum().reindex(b.index); b['atr']=pd.concat([b.high-b.low,(b.high-b.close.shift()).abs(),(b.low-b.close.shift()).abs()],axis=1).max(axis=1).rolling(14).mean(); x=signals(b)
    rules={'baseline':pd.Series(True,index=b.index),'RSI slope':x.slope<0,'RSI divergence':x['regular_div_-1'],'momentum':x.momentum<0,'candlestick':x['opposing_body_1'],'volume pressure':x['volume_pressure_1'],'structure break':x['structure_break_1'],'liquidity rejection':(b.high>b.high.shift().rolling(20).max())&(b.close<b.high.shift().rolling(20).max())}
    flow_status='not requested'; flow_audit=pd.DataFrame(); flow_daily=pd.DataFrame()
    if folder.strip():
        try:
            o,a=aggregate(folder,start,end,lambda n,t:progress(n,t,'Order flow')); flow_daily=a.copy(); o=features(o,b)
            w=o.reindex(pd.date_range(start,end,freq='15min',inclusive='left')).copy()
            w['candle_volume']=b.volume.reindex(w.index); w['candle_high']=b.high.reindex(w.index); w['candle_low']=b.low.reindex(w.index)
            w['volume_error']=(w.volume-w.candle_volume).abs()/w.candle_volume.replace(0,np.nan)
            w['price_error']=np.maximum((w.high-w.candle_high).abs(),(w.low-w.candle_low).abs())
            w['missing']=w[['volume','candle_volume','price_error','volume_error']].isna().any(axis=1)
            w['volume_bad']=w.volume_error>.01; w['price_bad']=w.price_error>.11
            bad=w.missing|w.volume_bad|w.price_bad; flow_audit=w.loc[bad].reset_index(names='time')
            severe=w.missing|w.volume_bad|(w.price_error>1.)
            if severe.any() or a.id_gaps.sum() or w.price_bad.sum()>len(w)*.001:
                raise ValueError(f'Reconciliation: missing={w.missing.sum()}, volume={w.volume_bad.sum()}, price={w.price_bad.sum()}, ID gaps={a.id_gaps.sum()}')
            q=w.price_bad.reindex(o.index,fill_value=False)
            o.loc[q,['delta','diagonal_down']]=np.nan
            o.loc[q.rolling(4,min_periods=1).max().astype(bool),'cvd_change']=np.nan
            o.loc[q.rolling(21,min_periods=1).max().astype(bool),'rvol']=np.nan
            o.loc[q.groupby(o.index.floor('D')).cummax(),'vwap']=np.nan
            rules.update({'delta':(o.delta<-.1).where(o.delta.notna()),'CVD':(o.cvd_change<0).where(o.cvd_change.notna()),'VWAP':(b.close<o.vwap).where(o.vwap.notna()),'footprint':(o.diagonal_down>0).where(o.diagonal_down.notna()),'absorption proxy':((o.delta>.1)&((b.high-b.close)/(b.high-b.low).replace(0,np.nan)>.65)&(o.rvol>1.5)).where(o.delta.notna()&o.rvol.notna())}); flow_status='reconciled'
        except Exception as e: flow_status='unavailable: '+str(e)
    for name,parts in {'RSI divergence + VWAP':('RSI divergence','VWAP'),'RSI divergence + CVD':('RSI divergence','CVD'),'structure + CVD':('structure break','CVD'),'RSI divergence + candlestick':('RSI divergence','candlestick')}.items():
        if all(v in rules for v in parts):
            u,v=[rules[n].reindex(b.index).astype('boolean') for n in parts]; rules[name]=(u & v).where(u.notna() & v.notna())
    for name, parts in {'recovery technical OR':('RSI divergence','candlestick','structure break'), 'recovery flow OR':('RSI divergence + VWAP','RSI divergence + CVD','structure + CVD')}.items():
        if all(n in rules for n in parts):
            mask=rules[parts[0]].reindex(b.index).astype('boolean')
            for n in parts[1:]: mask=mask | rules[n].reindex(b.index).astype('boolean')
            rules[name]=mask
    # Reuse 3.08.6 swing-chain gate via its actual audit interface.
    import io,zipfile
    from phase3086 import audit
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w') as z:
        for name in ('patterns','candles','swings'): z.writestr(name+'.csv',rec[name].to_csv(index=False))
    buf.seek(0); audited,alternatives,labels,_=audit(buf); rec.update(refined=audited,alternatives=alternatives,manual_review=labels)
    original=audited[audited.significance!='rejected']; refined=original[original.refined_significance.isin(['major_candidate','local_candidate'])]; review=original[original.refined_significance=='needs_trend_review']
    # Graded trend strength uses only pre-detection measurements; no outcomes in selection.
    audited['trend_score']=np.clip(audited.prior_rise_atr/4,0,1)*.5+np.clip(audited.prior_duration_bars/12,0,1)*.3+audited.external_direction.eq('UP')*.2
    adaptive=audited[(audited.significance!='rejected')&(audited.trend_score>=.6)]
    recognition_audit,recovered=recover(audited,alternatives,b,rec['swings'],rec['coverage'],start,end)
    rec['recognition_audit']=recognition_audit; rec['recovered_patterns']=recovered
    rec['rejected_pattern_audit']=audited[audited.significance=='rejected'].copy()
    cohorts={'A_original':original,'B_refined':refined,'C_review':review,'D_graded':adaptive}; trades=[]; decisions=[]; summary=[]
    if not recovered.empty: cohorts['E_alternative']=recovered
    cohort_stats=[]; feature_rows=[]
    swings=rec["swings"].copy()
    for col in ("confirmed_at","pivot_close"): swings[col]=pd.to_datetime(swings[col],utc=True)
    stage_rules={"early":["RSI divergence + VWAP","RSI divergence + CVD","RSI divergence"],"breakout":["volume pressure","momentum","structure break","delta"],"retest":["candlestick","CVD","absorption proxy"]}
    for stage,names in stage_rules.items():
        available=[rules[n].reindex(b.index).astype("boolean") for n in names if n in rules]
        mask=available[0]
        for other in available[1:]: mask=mask | other
        rules["stage_"+stage]=mask
    rules["stage_router"]=rules["baseline"]
    rejection=(b.close<b.open)&(b.close<b.low.shift())
    for name in ('footprint','CVD'):
        if name in rules:
            rules['retest rejection + '+name]=rules[name].reindex(b.index).astype('boolean') & rejection

    for cohort,eligible in cohorts.items():
        cohort_stats.append(dict(cohort=cohort,patterns=len(eligible),breakdowns=int(eligible.breakdown_seen.sum()),retests=int(eligible.retest_seen.sum())))
        candidates=[]
        for r in eligible.itertuples():
            for mode,col in [('early','detected_at'),('breakout','breakout_at'),('retest','retest_at')]:
                t=getattr(r,col)
                if pd.isna(t) or (pd.notna(r.failure_at) and r.failure_at<=t): continue
                t=utc_ns(t)
                j=b.index.get_indexer([t])[0]; k=j-1
                if j<1 or t>=end or t<start: continue
                candidates.append((t,j,k,mode,r))
        for t,j,k,mode,r in candidates:
            entry=float(m.loc[t,'open'])*.9998 if t in m.index else np.nan
            feature_rows.append(dict(cohort=cohort,mode=mode,review_id=r.review_id,time=t,**behavior(b,r,k,entry,r.upper+.25*r.atr)))
        # Delayed entry requires a new closed bearish candle, not future outcome.
        for r in eligible.itertuples():
            for t in pd.date_range(utc_ns(r.detected_at)+pd.Timedelta(minutes=15), periods=8, freq='15min'):
                if t>=end or (pd.notna(r.failure_at) and t>=r.failure_at): break
                j=b.index.get_indexer([t])[0]
                if j<1: continue
                c=b.iloc[j-1]
                if j>=2 and c.close<c.open and c.close<b.low.iloc[j-2]:
                    candidates.append((t,j,j-1,'delayed',r)); break
        candidates.sort(key=lambda v:(v[0],v[4].review_id)); fee=.0005; slip=.0002
        experiments=[(md,n,'fixed','none') for md in ('early','breakout','retest') for n in rules if not n.startswith("stage_")]
        experiments += [('lifecycle',n,'fixed','none') for n in rules if not n.startswith('stage_')]
        experiments += [(md,'stage_'+md,'fixed','none') for md in stage_rules]
        experiments += [('lifecycle','stage_router','fixed','none')]
        experiments += [(md,n,policy,trail) for md,names in stage_rules.items() for n in names if n in rules for policy,trail in [('structure_trail','none'),('fixed','be_0.5')]]
        experiments += [(md,'baseline',policy,trail) for md in ('early','breakout','retest','lifecycle') for policy,trail in [('fixed','be_0.5'),('fixed','be_1.0'),('structure_trail','none'),('partial_1r','none')]]
        experiments += [('retest',n,'fixed','none') for n in rules if n.startswith('retest rejection + ')]
        experiments += [('delayed','baseline','fixed','none'),('lifecycle','baseline','fixed','none|reentry'),('lifecycle','baseline','fixed','none|buffer01'),('lifecycle','baseline','fixed','none|buffer05')]
        for idx,(mode,rule,policy,trail) in enumerate(experiments):
            progress(list(cohorts).index(cohort)*len(experiments)+idx, len(cohorts)*len(experiments),cohort+' independent confirmation replay'); last=None; rr=[]; entered=set(); stopped=set(); retried=set(); stop_times={}; experiment=rule if policy=='fixed' and trail=='none' else rule+' | '+policy+' | '+trail
            for t,j,k,md,r in candidates:
                if mode!='lifecycle' and md!=mode: continue
                if md=='delayed' and mode!='delayed' and '|reentry' not in trail: continue
                retry=r.review_id in stopped and r.review_id not in retried and '|reentry' in trail and md in ('breakout','retest','delayed') and bool(rules['structure break'].iloc[k])
                if retry and (utc_ns(b.index[k]) < utc_ns(stop_times[r.review_id]) or not bool(rejection.iloc[k])): retry=False
                if md=='delayed' and mode=='lifecycle' and not retry: continue
                reason='accepted'; mask=rules["stage_"+md if rule=="stage_router" else rule].reindex(b.index); flag=mask.iloc[k]
                if pd.isna(flag): reason='confirmation_unavailable'
                elif not bool(flag): reason='confirmation_rejected'
                elif r.review_id in entered and not retry: reason='pattern_already_traded'
                elif last is not None and t<=last: reason='overlap'
                elif t not in m.index: reason='missing_entry_minute'
                entry=float(m.loc[t,'open'])*(1-slip) if t in m.index else np.nan; stop=r.upper+(.1 if '|buffer01' in trail else .5 if '|buffer05' in trail else .25)*r.atr; dist=stop-entry; target=entry-2*dist
                if reason=='accepted' and (not np.isfinite(dist) or dist<=0 or target<=0): reason='invalid_risk'
                if reason=='accepted':
                    finish=min(j+49,len(b)-1,b.index.searchsorted(end)-1)
                    path,expected=minute_path(m,b,t,j,finish)
                    if not path.index.equals(expected): reason='incomplete_minute_data'
                    else:
                        out=replay(m,b,x,j,finish,entry,stop,target,-1,policy,fee,slip,trail=trail.split('|')[0]); entered.add(r.review_id);
                        if retry: retried.add(r.review_id)
                        if out.get('reason')=='stop': stopped.add(r.review_id); stop_times[r.review_id]=out['exit_minute']
                        else: stopped.discard(r.review_id)
                        last=out['exit_minute']; net=out['net_per_unit']/dist; rr.append(net); trades.append(dict(cohort=cohort,mode=mode,entry_stage=md,rule=experiment,review_id=r.review_id,reentry=retry,significance=r.refined_significance,side='SELL',structural_support_room_r=support_room(swings,t,entry,stop),entry_time=t,entry=entry,stop=stop,target=target,net_r=net,**{'feature_'+key:val for key,val in behavior(b,r,k,entry,stop).items()},**out))
                decisions.append(dict(cohort=cohort,mode=mode,entry_stage=md,rule=experiment,review_id=r.review_id,time=t,decision=reason))
            a=np.array(rr); equity=np.r_[0,a.cumsum()]; losses=-a[a<0].sum(); summary.append(dict(cohort=cohort,mode=mode,rule=experiment,trades=len(a),wins=int((a>0).sum()),win_rate=100*(a>0).mean() if len(a) else np.nan,net_r=a.sum(),expectancy=a.mean() if len(a) else np.nan,profit_factor=pf(a),drawdown_r=(np.maximum.accumulate(equity)-equity).max(),status='INSUFFICIENT_SAMPLE' if len(a)<30 else 'UNVALIDATED'))
    rec.update(cohort_stats=pd.DataFrame(cohort_stats),flow_mismatches=flow_audit,flow_daily=flow_daily,refined=audited,summary=pd.DataFrame(summary),trades=pd.DataFrame(trades),decisions=pd.DataFrame(decisions),run_status=pd.DataFrame([dict(flow=flow_status,eligible=len(original),manual_validation=False,unseen_validation=False,combined_tests='exploratory same sample',funding=False)])); rec['candidate_features']=pd.DataFrame(feature_rows); rec['baseline_failure_detail'],rec['failure_feature_summary']=diagnose(rec['trades']); rec['alternative_audit']=alternative_audit(alternatives,b,rec['swings'],rec['coverage']); rec['missed_opportunities'],rec['recovery_comparison']=missed_report(rec['trades'],rec['decisions']); rec["post_exit_diagnostics"]=post_exit(rec["trades"],m,end); return reports(rec)
