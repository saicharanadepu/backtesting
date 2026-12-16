"""Phase 3.06 pilot: causal trade aggregation and independent order-flow tests."""
import pandas as pd
import numpy as np
from pathlib import Path
import zipfile,json, gc, os, hashlib, tempfile, io
from phase3082_engine import run, candidates, reports
from phase303 import make_rule
from phase305 import signals
from phase3082_replay import replay
from phase3083_features import behavior
from phase3081 import execute as geometry_audit
from phase2_recognition import bars15

class ValidationError(ValueError):
    def __init__(self,counts,audit,mismatches):
        super().__init__('Order flow validation failed: '+json.dumps(counts))
        self.counts=counts; self.audit=audit; self.mismatches=mismatches

RULES=('delta','cvd','rvol_delta','vwap','profile','imbalance','absorption_proxy')

from phase3067 import aggregate, features as build_orderflow_features

def execute(data,folder,report,start,end,fee,slip,progress=lambda n,t,label:None):
    if fee!=5 or slip!=2: raise ValueError('Use frozen costs: 5 bps fee and 2 bps slippage')
    root=Path(__file__).parent
    geometry=geometry_audit(data,root/'Phase3_07_results.zip',report,lambda n,t:progress(n,t,'Geometry audit'))['geometry_candidates'].set_index('review_id')
    o,audit=aggregate(folder,start,end,lambda n,t:progress(n,t,"Order-flow days"))
    progress(0,1,"Validating data and preparing features")
    with zipfile.ZipFile(report) as z:
        meta=json.loads(z.read('metadata.json')); f,coverage=candidates(z)
    if pd.Timestamp(meta['start'])!=start or pd.Timestamp(meta['end'])!=end: raise ValueError('Frozen report dates must match')
    f=f[f.pattern.eq("Double Top") & f.side.eq(-1)].copy()
    coverage=coverage[coverage.pattern.eq("Double Top")]
    f.detected_at=pd.to_datetime(f.detected_at,utc=True)
    b=bars15(data,int(start.timestamp()),int(end.timestamp())); b.index-=pd.Timedelta(minutes=15)
    b['atr']=pd.concat([b.high-b.low,(b.high-b.close.shift()).abs(),(b.low-b.close.shift()).abs()],axis=1).max(axis=1).rolling(14).mean()
    m=data[['timestamp','open','high','low','close','volume']].copy(); m.index=pd.to_datetime(m.pop('timestamp'),unit='s',utc=True); m=m.sort_index(); b['volume']=m.volume.resample('15min').sum().reindex(b.index)
    for label, frame, required in [('order flow', o, ['buy','sell','volume','notional','high','low']), ('candles', b, ['volume','high','low'])]:
        missing=set(required)-set(frame.columns)
        if missing: raise ValueError(f'{label}: missing columns {sorted(missing)}')
        if not frame.index.is_unique: raise ValueError(f'{label}: duplicate timestamps; inspect source/cache before replay')
        if not isinstance(frame.index,pd.DatetimeIndex) or frame.index.tz is None: raise ValueError(f'{label}: expected timezone-aware timestamps')
    o=build_orderflow_features(o,b)
    o['volume_relative_error']=(o.volume-b.volume).abs()/b.volume.replace(0,np.nan)
    o['price_error']=np.maximum((o.high-b.high).abs(),(o.low-b.low).abs())
    # bars15 includes up to 30 days of candle-only warmup. Validate only requested dates.
    window=(o.index>=start)&(o.index<end)
    check=o.loc[window].copy()
    check['candle_volume']=b.volume.loc[window]
    check['candle_high']=b.high.loc[window]
    check['candle_low']=b.low.loc[window]
    check['missing_flow']=check.volume.isna()
    check['price_mismatch']=check.price_error.gt(.11)
    check['volume_mismatch']=check.volume_relative_error.gt(.01)|~np.isfinite(check.volume_relative_error)
    bad=check[['missing_flow','price_mismatch','volume_mismatch']].any(axis=1)
    counts={k:int(check[k].sum()) for k in ('missing_flow','price_mismatch','volume_mismatch')}
    counts.update(id_gaps=int(audit.id_gaps.sum()),warmup_bars=int((o.index<start).sum()),checked_bars=len(check))
    # Allow only sparse, small price-only discrepancies; quarantine dependent signals.
    severe=check.missing_flow | check.volume_mismatch | ~np.isfinite(check.price_error) | check.price_error.gt(1.0)
    if severe.any() or counts['id_gaps'] or counts['price_mismatch'] > len(check)*.001:
        raise ValidationError(counts,audit,check.loc[bad].reset_index())
    o['price_quarantined']=check.price_mismatch.reindex(o.index,fill_value=False)
    quarantine_mask=o.price_quarantined.astype(bool)
    # Rolling features remain unavailable until contaminated observations leave their windows.
    valid=~quarantine_mask
    cvd_valid=~quarantine_mask.rolling(4,min_periods=1).max().astype(bool)
    rvol_valid=~quarantine_mask.rolling(21,min_periods=1).max().astype(bool)
    vwap_valid=~quarantine_mask.groupby(o.index.floor('D')).cummax()
    o.loc[~valid,['delta','poc','imbalance']]=np.nan
    o.loc[~cvd_valid,'cvd_change']=np.nan
    o.loc[~rvol_valid,'rvol']=np.nan
    o.loc[~vwap_valid,'vwap']=np.nan
    o['cvd_contains_quarantined']=quarantine_mask.cummax()
    advanced=['low_buy','low_sell','high_buy','high_sell','stack_up','stack_down','diagonal_up','diagonal_down']
    o.loc[quarantine_mask,advanced]=np.nan
    o.loc[~vwap_valid,['session_poc','session_val','session_vah','hvn','lvn']]=np.nan
    market=behavior(b,o)
    x=signals(b); rows=[]; trades=[]; skips=[]; comparisons=[]; diagnostics=[]
    concepts=('single_imbalance','stack','bar_delta_divergence','absorption_proxy','exhaustion_proxy','prior_value_rejection','effort_result')
    variants=('none','loss_early','loss_confirmed','loss_reversal','loss_stagnation','loss_combined')
    total=17
    day=b.index.floor('D')
    raw_delta=o.buy-o.sell
    o['delta_absolute']=raw_delta.where(valid)
    o['session_cvd']=raw_delta.groupby(day).cumsum().where(vwap_valid)
    micro={}
    for tf in (1,5):
        mm=m.resample(f'{tf}min',label='right',closed='left').agg({'close':'last','high':'max','low':'min','volume':'sum'})
        for sd in (1,-1):
            br=mm.close.lt(mm.low.shift().rolling(3).min()) if sd==1 else mm.close.gt(mm.high.shift().rolling(3).max())
            micro[tf,sd]=br.reindex(b.index+pd.Timedelta(minutes=15),fill_value=False).set_axis(b.index)
    for side in (-1,):
        base=make_rule(x,'rsi_slope',True); control=None; highwin=None; balanced=None
        vwap=side*(b.close-o.vwap)>0; rv=(o.rvol>1.5)&(side*o.delta>.1)
        entry=vwap if side==1 else (vwap & (o.rvol>1.5))
        opposite=side*(b.close-o.vwap)<0
        pressure=(o.rvol>1.5)&(side*o.delta<-.1)
        confirmed=opposite & opposite.shift(1,fill_value=False) & (side*o.cvd_change<0) & x[f'structure_break_{side}']
        def directional(sd):
            span=(b.high-b.low).replace(0,np.nan)
            extreme=b.low if sd==1 else b.high
            prior=extreme.groupby(day).cummin() if sd==1 else extreme.groupby(day).cummax()
            prior=prior.groupby(day).shift()
            near=sd*(extreme-prior)<=.1*b.atr
            recovery=sd*(b.close-extreme)/span>=.5
            aggression=o.low_sell if sd==1 else o.high_buy
            opposing=o.low_buy if sd==1 else o.high_sell
            edge=o.session_val if sd==1 else o.session_vah
            edge=edge.groupby(day).shift()
            initiative=sd*o.delta>0
            avail=valid & o.volume.notna()
            result={
                'single_imbalance':o['diagonal_up' if sd==1 else 'diagonal_down'].gt(0),
                'stack':o['stack_up' if sd==1 else 'stack_down'].eq(True),
                'bar_delta_divergence':near & initiative,
                'absorption_proxy':near & recovery & (aggression>opposing*2) & (aggression>aggression.shift().rolling(20).median()) & (aggression>0),
                'exhaustion_proxy':near & recovery & (aggression<aggression.shift()) & (aggression.shift()<aggression.shift(2)) & (sd*(extreme-extreme.shift())<=0),
                'prior_value_rejection':(sd*(extreme-edge)<0)&(sd*(b.close-edge)>0),
                'effort_result':near & recovery & (o.rvol>1.5) & (span<b.atr)}
            result['absorption_proxy'] &= rvol_valid
            result['exhaustion_proxy'] &= ~quarantine_mask.rolling(3,min_periods=1).max().astype(bool)
            return {k:(v & avail).fillna(False).astype(bool) for k,v in result.items()}
        favorable=directional(side); adverse=directional(-side)
        for name in concepts:
            o[f'signal_{side}_{name}']=favorable[name]
            diagnostics.append(dict(side=side,concept=name,signals=int(favorable[name].sum()),adverse_signals=int(adverse[name].sum()),entry_context_overlap=int((entry&favorable[name]).sum()),structure_overlap=int((adverse[name]&x[f'structure_break_{side}']).sum())))
        imb=adverse['single_imbalance']
        mom=side*x.momentum<0
        structure=x[f'structure_break_{side}'].fillna(False)
        body=x[f'opposing_body_{side}'].fillna(False)
        adverse.update(dict(imb_momentum=imb & mom,imb_structure=imb & structure,imb_body=imb & body,imb_persistent=imb & imb.shift(1,fill_value=False),imb_cvd=imb & (side*o.cvd_change<0),imb_either=imb & (mom|structure),imb_regime=imb & (side*(b.close-o.vwap)<0),imb_exhaustion=imb & adverse['exhaustion_proxy']))
        context=adverse['imb_regime']
        adverse.update(imb_regime_exhaustion=context & adverse['exhaustion_proxy'],imb_regime_structure=context & structure,imb_regime_momentum=context & mom,imb_regime_or_exhaustion=context | (imb & adverse['exhaustion_proxy']),imb_regime_5m=context & micro[5,side],imb_regime_1m=context & micro[1,side])
        for name in ('imb_regime_exhaustion','imb_regime_structure','imb_regime_momentum','imb_regime_or_exhaustion','imb_regime_5m','imb_regime_1m'):
            diagnostics.append(dict(side=side,concept=name,adverse_signals=int(adverse[name].sum())))
        rules=('imb_regime_5m','imb_regime_momentum') if side==1 else ('imb_cvd',)
        policies=[('profit',r,'bal_none_60_0.35_0.25_0') for r in rules] if side==1 else [('profit','imb_cvd','loss_confirmed')]
        results=[]; ledgers=[]; skipped=[]; blocked=[]
        for variant in ('DT01_control','DT02_uptrend','DT03_volume','DT04_uptrend_volume','DT05_neckline','DT06_fixed_exit','DT07_neckline_reclaim','MB_sweep','MB_run','MB_absorption','MB_exhaustion','MB_silent','MB_footprint','MB_delta','MB_cvd','MB_adaptive','MB_veto'):
            xx=x.copy(); xx['trail_vwap']=o.vwap; xx['loss_structure']=structure; xx['loss_momentum']=mom; xx['loss_micro']=micro[5,side]; xx['loss_flow']=adverse['imb_cvd']; xx['loss_context']=opposite.fillna(False)
            xx[f'volume_pressure_{side}']=adverse['imb_cvd']
            ff=f.copy()
            # True trough boundary replaces only entry edge in DT05; upper stop unchanged.
            if variant=='DT05_neckline':
                ff['lower']=ff.review_id.map(geometry.neckline)
            def rule(row,k):
                ok,why=base(row,k)
                if not ok:return False,why
                if not bool(entry.iloc[k]):return False,'orderflow_filter'
                if variant.startswith('MB_'):
                    name=variant[3:]
                    obs=market.iloc[k]
                    if not obs.available:return False,'market_data_unavailable'
                    passed=(obs.decision=='SELL' if name=='adaptive' else obs.decision!='BUY' if name=='veto' else bool(obs[f'-1_{name}']))
                    if not passed:return False,'market_'+name
                g=geometry.loc[row.review_id] if row.review_id in geometry.index else None
                if variant in ('DT02_uptrend','DT04_uptrend_volume') and (g is None or g.get('prior_uptrend') != True):return False,'prior_uptrend'
                if variant in ('DT03_volume','DT04_uptrend_volume') and (g is None or not g.get('peak2_volume_ratio',np.nan)<1):return False,'peak_volume'
                if variant=='DT07_neckline_reclaim' and (g is None or not np.isfinite(g.get('neckline',np.nan))):return False,'missing_neckline'
                return True,'accepted'
            # Callback receives the candidate ID via an optional engine argument.
            def cb(j,e,en,st,ta,sd,review_id):
                neck=geometry.loc[review_id,'neckline'] if variant=='DT07_neckline_reclaim' else None
                return replay(m,b,xx,j,e,en,st,ta,sd,'minute_fixed' if variant in ('DT06_fixed_exit','DT07_neckline_reclaim') else 'profit:volume',fee/10000,slip/10000,'none' if variant in ('DT06_fixed_exit','DT07_neckline_reclaim') else 'loss_confirmed',neckline=neck)
            t,sk=run(b,ff,side,'breakout',2,.5,fee/10000,slip/10000,.01,10000,rule,exit_rule=cb,progress=lambda n,t,label:progress(n,t,f'{variant}: {label}'),with_id=True)
            t['pattern']='Double Top'; t['config']='-1:profit:imb_cvd:loss_confirmed'; sk['config']=variant; sk['pattern']='Double Top'
            summary,ledger,_,overlap,_,_=reports(t,sk,coverage,m,audit,fee,slip,progress)
            summary=summary[(summary.scope=='Double Top') & (summary.portfolio=='balanced')].copy(); summary['variant']=variant
            ledger=ledger[(ledger.scope=='Double Top') & (ledger.portfolio=='balanced')].copy() if len(ledger) else pd.DataFrame(columns=['review_id','entry_time','fixed_100_pnl']); ledger['variant']=variant
            results.append(summary); ledgers.append(ledger); skipped.append(sk); overlap['variant']=variant; blocked.append(overlap)
            progress(len(results),total,'Experiments completed')
        summary=pd.concat(results,ignore_index=True); ledger=pd.concat(ledgers,ignore_index=True)
        with zipfile.ZipFile(root/'Phase3_07_results.zip') as z: old=pd.read_csv(z.open('trades.csv'))
        old=old[(old.scope=='Double Top') & (old.portfolio=='balanced')]
        control=ledger[ledger.variant=='DT01_control']
        if len(control)!=len(old) or not np.isclose(control.fixed_100_pnl.sum(),old.fixed_100_pnl.sum(),atol=.01):raise ValueError('Frozen control parity failed; no comparison promoted')
        comparisons=[]
        for variant in summary.variant:
            g=ledger[ledger.variant==variant]
            c=control[['review_id','entry_time','fixed_100_pnl']].merge(g[['review_id','entry_time','fixed_100_pnl']],on=['review_id','entry_time'],how='outer',suffixes=('_control','_test'),indicator=True)
            c['variant']=variant; comparisons.append(c)
        comparison=pd.concat(comparisons,ignore_index=True)
        for variant in summary.variant:
            q=comparison[comparison.variant==variant]; a=q.fixed_100_pnl_control; b=q.fixed_100_pnl_test
            mask=summary.variant==variant
            for name,value in dict(winners_preserved=((a>0)&(b>0)).sum(),winners_to_losses=((a>0)&(b<0)).sum(),winners_skipped=((a>0)&(q._merge=='left_only')).sum(),losses_to_winners=((a<0)&(b>0)).sum(),losses_reduced=((a<0)&(b<0)&(b>a)).sum(),losses_skipped=((a<0)&(q._merge=='left_only')).sum()).items():summary.loc[mask,name]=int(value)
        evidence=market.copy(); evidence["signal_close"]=evidence.index+pd.Timedelta(minutes=15)
        diagnostics=control.merge(evidence.reset_index(drop=True),left_on="entry_time",right_on="signal_close",how="left",validate="many_to_one")
        diagnostics["outcome"]=np.select([diagnostics.fixed_100_pnl>0,diagnostics.fixed_100_pnl<0],["WIN","LOSS"],default="FLAT")
        return dict(market_evidence=evidence.reset_index(drop=True),control_diagnostics=diagnostics,summary=summary,trades=ledger,signal_skips=pd.concat(skipped),overlap_skips=pd.concat(blocked),comparison=comparison,data_audit=audit,geometry=geometry.reset_index())
