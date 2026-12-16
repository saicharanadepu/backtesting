"""Phase 3.06 pilot: causal trade aggregation and independent order-flow tests."""
import pandas as pd
import numpy as np
from pathlib import Path
import zipfile,json, gc, os, hashlib, tempfile, io
from phase301 import run
from phase303 import make_rule
from phase305 import signals
from phase3069_replay import replay
from phase2_recognition import bars15

class ValidationError(ValueError):
    def __init__(self,counts,audit,mismatches):
        super().__init__('Order flow validation failed: '+json.dumps(counts))
        self.counts=counts; self.audit=audit; self.mismatches=mismatches

RULES=('delta','cvd','rvol_delta','vwap','profile','imbalance','absorption_proxy')

from phase3067 import aggregate, features as build_orderflow_features

def execute(data,folder,report,start,end,fee,slip,progress=lambda n,t:None):
    o,audit=aggregate(folder,start,end,progress)
    with zipfile.ZipFile(report) as z:
        meta=json.loads(z.read('metadata.json')); f=pd.read_csv(z.open('independent_flags.csv'))
    if pd.Timestamp(meta['start'])!=start or pd.Timestamp(meta['end'])!=end: raise ValueError('Frozen report dates must match')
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
    x=signals(b); rows=[]; trades=[]; skips=[]; comparisons=[]; diagnostics=[]
    concepts=('single_imbalance','stack','bar_delta_divergence','absorption_proxy','exhaustion_proxy','prior_value_rejection','effort_result')
    variants=('none','loss_early','loss_confirmed','loss_reversal','loss_stagnation','loss_combined')
    total=66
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
    for side in (1,-1):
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
        policies=[]
        for r in rules:
            base_trail='none' if side==1 else 'loss_confirmed'
            policies.extend([('profit',r,base_trail),('profit',r,'loss_early' if side==1 else 'none')])
            # Full factorial for loss thresholds; two separate profit-only tests.
            for w in (30,45,60):
                for a in (.25,.35,.5):
                    for fraction in (.25,.5):
                        policies.append(('profit',r,f'bal_{base_trail.replace("loss_confirmed","confirmed")}_{w}_{a}_{fraction}_0'))
            for peak in (.5,.75):
                policies.append(('profit',r,f'bal_{base_trail.replace("loss_confirmed","confirmed")}_0_0.35_0.5_{peak}'))
        for gate,r,trail in policies:
            xx=x.copy(); xx['trail_vwap']=o.vwap; xx['loss_structure']=structure; xx['loss_momentum']=mom; xx['loss_micro']=micro[5,side]; xx['loss_flow']=adverse['imb_cvd']; xx['loss_context']=opposite.fillna(False); mask=entry.copy(); policy='minute_fixed'
            if gate=='entry': mask &= favorable[r]
            if gate=='retained':
                xx[f'volume_pressure_{side}']=confirmed if side==1 else adverse['prior_value_rejection']; policy='profit:volume'
            elif gate=='entry' or r=='frozen':
                xx[f'volume_pressure_{side}']=(confirmed if side==1 else pressure).fillna(False); policy=('profit' if side==1 else 'both')+':volume'
            elif gate in ('profit','loss','both'):
                xx[f'volume_pressure_{side}']=adverse[r]; policy=gate+':volume'
            def rule(row,k):
                ok,why=base(row,k); return bool(ok and mask.iloc[k]),why if not ok else 'orderflow_filter'
            cb=lambda j,e,en,st,ta,sd: replay(m,b,xx,j,e,en,st,ta,sd,policy,fee/10000,slip/10000,trail)
            t,sk=run(b,f,side,'breakout',2,.5,fee/10000,slip/10000,.01,10000,rule,exit_rule=cb)
            key=f'{side}:{gate}:{r}:{trail}';
            t['notional']=t.entry*t.qty; t['initial_risk']=abs(t.entry-t.stop)*t.qty; t['margin_at_1x']=t.notional; t['margin_at_10x']=t.notional/10; t['outcome']=np.select([t.pnl>0.01,t.pnl<-.01],['win','loss'],default='cost_to_cost'); t['config']=key; sk['config']=key; trades.append(t); skips.append(sk)
            eq=np.r_[10000,t.equity.to_numpy(float)]; loss=-t.loc[t.pnl<0,'pnl'].sum(); resolved=t.reason.isin(['target','stop','trailed_stop']).sum()
            rows.append(dict(config=key,trades=len(t),resolved=resolved,net_pnl=t.pnl.sum(),win_rate_pct=100*(t.pnl>.01).mean(),breakeven=int(t.pnl.abs().le(.01).sum()),losses=int(t.pnl.lt(-.01).sum()),profit_factor=t.loc[t.pnl>0,'pnl'].sum()/loss if loss else np.nan,drawdown_pct=100*max(1-eq/np.maximum.accumulate(eq)),expectancy=t.pnl.mean(),signal_exits=int(t.reason.eq('signal_exit').sum()),average_win=t.loc[t.pnl>.01,'pnl'].mean(),average_loss=t.loc[t.pnl<-.01,'pnl'].mean(),targets=int(t.reason.eq('target').sum()),screen='INSUFFICIENT' if resolved<500 else 'REVIEW'))
            tc=t[['review_id','entry_time','pnl','qty','reason']]
            if gate=='profit' and r=='single_imbalance' and trail=='none': highwin=tc.copy()
            if trail==base_trail: control=tc.copy()
            else:
                c=control.merge(tc,on=['review_id','entry_time'],how='outer',suffixes=('_control','_test'),indicator=True); c['config']=key; c['transition']=[('win' if a>.01 else 'loss' if a<-.01 else 'flat')+'_to_'+('win' if b>.01 else 'loss' if b<-.01 else 'flat') if match=='both' else str(match) for a,b,match in zip(c.pnl_control,c.pnl_test,c._merge)]; c['delta_per_unit']=c.pnl_test/c.qty_test-c.pnl_control/c.qty_control; comparisons.append(c.assign(control_type='matched_champion'))
            if r=='imb_regime' and trail=='none' and gate=='profit': balanced=tc.copy()
            if balanced is not None:
                h=balanced.merge(tc,on=['review_id','entry_time'],how='outer',suffixes=('_control','_test'),indicator=True); h['config']=key; h['delta_per_unit']=h.pnl_test/h.qty_test-h.pnl_control/h.qty_control; comparisons.append(h.assign(control_type='balanced'))
            if highwin is not None:
                h=highwin.merge(tc,on=['review_id','entry_time'],how='outer',suffixes=('_control','_test'),indicator=True); h['config']=key; h['delta_per_unit']=h.pnl_test/h.qty_test-h.pnl_control/h.qty_control; comparisons.append(h.assign(control_type='single_imbalance'))
            progress(len(rows),total)
    return pd.DataFrame(rows),pd.concat(trades),pd.concat(skips),pd.concat(comparisons),audit,pd.DataFrame(diagnostics),o.reset_index()
