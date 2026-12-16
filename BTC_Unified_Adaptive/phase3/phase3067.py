"""Phase 3.06 pilot: causal trade aggregation and independent order-flow tests."""
import pandas as pd
import numpy as np
from pathlib import Path
import zipfile,json, gc, os, hashlib, tempfile, io
from phase301 import run
from phase303 import make_rule
from phase305 import signals
from phase3067_replay import replay
from phase2_recognition import bars15

class ValidationError(ValueError):
    def __init__(self,counts,audit,mismatches):
        super().__init__('Order flow validation failed: '+json.dumps(counts))
        self.counts=counts; self.audit=audit; self.mismatches=mismatches

RULES=('delta','cvd','rvol_delta','vwap','profile','imbalance','absorption_proxy')

def aggregate(folder,start,end,progress=lambda n,t:None):
    days=pd.date_range(start,end-pd.Timedelta(days=1),freq='D'); frames=[]; audits=[]
    for i,day in enumerate(days):
        p=Path(folder)/f'BTCUSDT-aggTrades-{day:%Y-%m-%d}.zip'
        # Cache only completed, validated daily aggregates; invalidate on source or code changes.
        stat=p.stat()
        key=hashlib.sha256(f'{p.resolve()}|{stat.st_size}|{stat.st_mtime_ns}|{hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}'.encode()).hexdigest()
        cache=Path(os.environ.get('LOCALAPPDATA', str(Path.home())))/'BTCResearchStudio'/'phase3067_daily'
        cache.mkdir(parents=True,exist_ok=True)
        cp=cache/(key+'.zip')
        if cp.exists():
            try:
                with zipfile.ZipFile(cp) as saved:
                    d=pd.read_csv(io.BytesIO(saved.read('bars.csv')),index_col='bar',parse_dates=['bar'])
                    audit=json.loads(saved.read('audit.json'))
                if len(d)!=audit['bars'] or audit['day']!=str(day.date()): raise ValueError('Cache mismatch')
                frames.append(d); audits.append(audit); progress(i+1,len(days)); continue
            except (ValueError, OSError, KeyError, zipfile.BadZipFile):
                cp.unlink(missing_ok=True)
        levels=None; last=None; count=0; gaps=0
        with zipfile.ZipFile(p) as z:
            names=[n for n in z.namelist() if n.endswith('.csv')]
            if len(names)!=1: raise ValueError(f'Expected one CSV: {p}')
            with z.open(names[0]) as f:
                for c in pd.read_csv(f,header=None,chunksize=25000,usecols=[0,1,2,5,6],dtype=str):
                    if count==0 and not str(c.iloc[0,0]).isdigit(): c=c.iloc[1:]
                    if c.empty: continue
                    ids=pd.to_numeric(c[0]); price=pd.to_numeric(c[1]); qty=pd.to_numeric(c[2]); ts=pd.to_datetime(pd.to_numeric(c[5]),unit='ms',utc=True); maker=c[6].str.lower()
                    if not maker.isin(['true','false']).all() or not np.isfinite(price).all() or not np.isfinite(qty).all() or (price<=0).any() or (qty<=0).any() or not ts.between(day,day+pd.Timedelta(days=1),inclusive='left').all(): raise ValueError(f'Invalid trades {p}')
                    dif=ids.diff().dropna(); gaps+=int((dif>1).sum())
                    if (dif<=0).any() or (last is not None and ids.iloc[0]<=last): raise ValueError(f'Duplicate or unordered IDs {p}')
                    if last is not None: gaps+=int(ids.iloc[0]>last+1)
                    last=ids.iloc[-1]; count+=len(c)
                    buy=qty.where(maker.eq('false'),0); sell=qty-buy
                    a=pd.DataFrame({'bar':ts.dt.floor('15min'),'level':np.floor(price/10)*10,'buy':buy,'sell':sell,'notional':price*qty,'volume':qty,'low':price,'high':price})
                    part=a.groupby(['bar','level']).agg({'buy':'sum','sell':'sum','notional':'sum','volume':'sum','low':'min','high':'max'})
                    levels=part if levels is None else pd.concat([levels,part]).groupby(level=[0,1]).agg({'buy':'sum','sell':'sum','notional':'sum','volume':'sum','low':'min','high':'max'})
                    del c,a,part,ids,price,qty,ts,maker,buy,sell,dif
        if levels is None: raise ValueError(f'Empty {p}')
        rows=[]; session=pd.Series(dtype=float)
        for stamp,g in levels.groupby(level=0):
            g=g.droplevel(0).sort_index(); v=g.volume.sum(); poc=g.volume.idxmax(); ranked=g.volume.sort_values(ascending=False); chosen=ranked.index[:np.searchsorted(ranked.cumsum().to_numpy(),.7*v)+1]
            # Diagonal comparisons require actual adjacent price bins and nonzero opposing volume.
            idx=np.arange(g.index.min(),g.index.max()+10,10); h=g.reindex(idx,fill_value=0)
            up=(h.buy>=3*h.sell.shift(1)) & (h.sell.shift(1)>0) & (h.buy>0)
            dn=(h.sell>=3*h.buy.shift(-1)) & (h.buy.shift(-1)>0) & (h.sell>0)
            stack_up=bool(up.rolling(3).sum().eq(3).any()); stack_down=bool(dn.rolling(3).sum().eq(3).any())
            session=session.add(g.volume,fill_value=0).sort_index(); grid=session.reindex(np.arange(session.index.min(),session.index.max()+10,10),fill_value=0)
            vals=grid.to_numpy(); center=int(np.argmax(vals)); lo=hi=center; total=vals[center]
            while total<.7*vals.sum() and (lo>0 or hi<len(vals)-1):
                left=vals[lo-1] if lo>0 else -1; right=vals[hi+1] if hi<len(vals)-1 else -1
                if left>=right: lo-=1; total+=vals[lo]
                else: hi+=1; total+=vals[hi]
            nodes=grid[(grid>grid.shift(1))&(grid>grid.shift(-1))]; valleys=grid[(grid<grid.shift(1))&(grid<grid.shift(-1))&(grid>0)]
            mid=(g.high.max()+g.low.min())/2
            nearest=lambda a: float(min(a.index,key=lambda z:abs(z+5-mid))+5) if len(a) else np.nan
            edge_low=h.iloc[:max(1,int(np.ceil(len(h)*.25)))]; edge_high=h.iloc[-max(1,int(np.ceil(len(h)*.25))):]
            extra=dict(low_buy=edge_low.buy.sum(),low_sell=edge_low.sell.sum(),high_buy=edge_high.buy.sum(),high_sell=edge_high.sell.sum(),stack_up=stack_up,stack_down=stack_down,diagonal_up=int(up.sum()),diagonal_down=int(dn.sum()),session_poc=grid.index[center]+5,session_val=grid.index[lo],session_vah=grid.index[hi]+10,hvn=nearest(nodes),lvn=nearest(valleys))
            rows.append(dict(**extra,bar=stamp,buy=g.buy.sum(),sell=g.sell.sum(),volume=v,notional=g.notional.sum(),low=g.low.min(),high=g.high.max(),poc=poc+5,val=min(chosen),vah=max(chosen)+10,imbalance=(g.buy>=3*g.sell).sum()-(g.sell>=3*g.buy).sum()))
        d=pd.DataFrame(rows).set_index('bar'); audit=dict(day=str(day.date()),trades=count,bars=len(d),id_gaps=gaps)
        fd,tmp=tempfile.mkstemp(dir=cache,suffix='.tmp'); os.close(fd)
        try:
            with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_DEFLATED) as saved:
                saved.writestr('bars.csv',d.to_csv()); saved.writestr('audit.json',json.dumps(audit))
            os.replace(tmp,cp)
        finally:
            Path(tmp).unlink(missing_ok=True)
        frames.append(d); audits.append(audit); del levels,rows; gc.collect(); progress(i+1,len(days))
    return pd.concat(frames),pd.DataFrame(audits)

def features(o,b):
    o=o.reindex(b.index).copy(); o['delta']=(o.buy-o.sell)/o.volume; o['cvd']= (o.buy-o.sell).cumsum(); o['cvd_change']=o.cvd.diff(3); o['rvol']=o.volume/o.volume.shift().rolling(20).mean(); day=o.index.floor('D'); o['vwap']=o.notional.groupby(day).cumsum()/o.volume.groupby(day).cumsum(); return o

def execute(data,folder,report,start,end,fee,slip,progress=lambda n,t:None):
    o,audit=aggregate(folder,start,end,progress)
    with zipfile.ZipFile(report) as z:
        meta=json.loads(z.read('metadata.json')); f=pd.read_csv(z.open('independent_flags.csv'))
    if pd.Timestamp(meta['start'])!=start or pd.Timestamp(meta['end'])!=end: raise ValueError('Frozen report dates must match')
    f.detected_at=pd.to_datetime(f.detected_at,utc=True)
    b=bars15(data,int(start.timestamp()),int(end.timestamp())); b.index-=pd.Timedelta(minutes=15)
    b['atr']=pd.concat([b.high-b.low,(b.high-b.close.shift()).abs(),(b.low-b.close.shift()).abs()],axis=1).max(axis=1).rolling(14).mean()
    m=data[['timestamp','open','high','low','close','volume']].copy(); m.index=pd.to_datetime(m.pop('timestamp'),unit='s',utc=True); m=m.sort_index(); b['volume']=m.volume.resample('15min').sum().reindex(b.index)
    o=features(o,b); o['volume_relative_error']=(o.volume-b.volume).abs()/b.volume.replace(0,np.nan); o['price_error']=np.maximum((o.high-b.high).abs(),(o.low-b.low).abs())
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
    policies=[('champion','frozen','none'),('profit','single_imbalance','none'),('profit','imb_regime','none'),('profit','imb_cvd','none'),('retained','frozen','be_0.5')]
    policies += [('profit',r,t) for r in ('imb_regime','imb_regime_exhaustion','imb_regime_structure','imb_regime_momentum','imb_regime_or_exhaustion','imb_regime_5m','imb_regime_1m') for t in ('none','imb_partial25','imb_lock25')]
    policies += [('profit','imb_regime',t) for t in ('imb_partial50','imb_atr','imb_be','imb_lock50','selective_giveback')]
    policies += [('both','imb_regime_structure','none'),('both','imb_regime_5m','none')]
    total=2*len(policies)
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
        for gate,r,trail in policies:
            xx=x.copy(); xx['trail_vwap']=o.vwap; mask=entry.copy(); policy='minute_fixed'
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
            if control is None: control=tc.copy()
            else:
                c=control.merge(tc,on=['review_id','entry_time'],how='outer',suffixes=('_control','_test'),indicator=True); c['config']=key; c['delta_per_unit']=c.pnl_test/c.qty_test-c.pnl_control/c.qty_control; comparisons.append(c.assign(control_type='frozen'))
            if r=='imb_regime' and trail=='none' and gate=='profit': balanced=tc.copy()
            if balanced is not None:
                h=balanced.merge(tc,on=['review_id','entry_time'],how='outer',suffixes=('_control','_test'),indicator=True); h['config']=key; h['delta_per_unit']=h.pnl_test/h.qty_test-h.pnl_control/h.qty_control; comparisons.append(h.assign(control_type='balanced'))
            if highwin is not None:
                h=highwin.merge(tc,on=['review_id','entry_time'],how='outer',suffixes=('_control','_test'),indicator=True); h['config']=key; h['delta_per_unit']=h.pnl_test/h.qty_test-h.pnl_control/h.qty_control; comparisons.append(h.assign(control_type='single_imbalance'))
            progress(len(rows),total)
    return pd.DataFrame(rows),pd.concat(trades),pd.concat(skips),pd.concat(comparisons),audit,pd.DataFrame(diagnostics),o.reset_index()
