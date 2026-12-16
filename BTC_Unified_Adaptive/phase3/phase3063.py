"""Phase 3.06 pilot: causal trade aggregation and independent order-flow tests."""
import pandas as pd
import numpy as np
from pathlib import Path
import zipfile,json
from phase301 import run
from phase303 import make_rule
from phase305 import signals
from phase3051 import replay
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
        parts=[]; last=None; count=0; gaps=0
        with zipfile.ZipFile(p) as z:
            names=[n for n in z.namelist() if n.endswith('.csv')]
            if len(names)!=1: raise ValueError(f'Expected one CSV: {p}')
            with z.open(names[0]) as f:
                for c in pd.read_csv(f,header=None,chunksize=250000,dtype=str):
                    if count==0 and not str(c.iloc[0,0]).isdigit(): c=c.iloc[1:]
                    if c.shape[1]<7: raise ValueError(f'Unexpected schema {p}')
                    ids=pd.to_numeric(c[0]); price=pd.to_numeric(c[1]); qty=pd.to_numeric(c[2]); ts=pd.to_datetime(pd.to_numeric(c[5]),unit='ms',utc=True); maker=c[6].str.lower()
                    if not maker.isin(['true','false']).all() or not np.isfinite(price).all() or not np.isfinite(qty).all() or (price<=0).any() or (qty<=0).any() or not ts.between(day,day+pd.Timedelta(days=1),inclusive='left').all(): raise ValueError(f'Invalid trades {p}')
                    dif=ids.diff().dropna(); gaps+=int((dif>1).sum())
                    if (dif<=0).any() or (last is not None and ids.iloc[0]<=last): raise ValueError(f'Duplicate or unordered IDs {p}')
                    if last is not None: gaps+=int(ids.iloc[0]>last+1)
                    last=ids.iloc[-1]; count+=len(c)
                    buy=qty.where(maker.eq('false'),0); sell=qty-buy
                    a=pd.DataFrame({'bar':ts.dt.floor('15min'),'level':np.floor(price/10)*10,'buy':buy,'sell':sell,'notional':price*qty,'volume':qty,'low':price,'high':price})
                    parts.append(a.groupby(['bar','level']).agg({'buy':'sum','sell':'sum','notional':'sum','volume':'sum','low':'min','high':'max'}))
        if not parts: raise ValueError(f'Empty {p}')
        levels=pd.concat(parts).groupby(level=[0,1]).agg({'buy':'sum','sell':'sum','notional':'sum','volume':'sum','low':'min','high':'max'})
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
            extra=dict(stack_up=stack_up,stack_down=stack_down,diagonal_up=int(up.sum()),diagonal_down=int(dn.sum()),session_poc=grid.index[center]+5,session_val=grid.index[lo],session_vah=grid.index[hi]+10,hvn=nearest(nodes),lvn=nearest(valleys))
            rows.append(dict(**extra,bar=stamp,buy=g.buy.sum(),sell=g.sell.sum(),volume=v,notional=g.notional.sum(),low=g.low.min(),high=g.high.max(),poc=poc+5,val=min(chosen),vah=max(chosen)+10,imbalance=(g.buy>=3*g.sell).sum()-(g.sell>=3*g.buy).sum()))
        d=pd.DataFrame(rows).set_index('bar'); frames.append(d); audits.append(dict(day=str(day.date()),trades=count,bars=len(d),id_gaps=gaps)); progress(i+1,len(days))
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
    advanced=['stack_up','stack_down','diagonal_up','diagonal_down']
    o.loc[quarantine_mask,advanced]=np.nan
    o.loc[~vwap_valid,['session_poc','session_val','session_vah','hvn','lvn']]=np.nan
    x=signals(b); rows=[]; trades=[]; skips=[]; comparisons=[]
    concepts=('vwap_only','stack','cvd','delta','rvol','stack_cvd','stack_rvol','adaptive')
    policies=[('champion','frozen'),('champion','fixed')]+[('entry',c) for c in concepts]+[(gate,c) for c in ('absorption','exhaustion','confirmed') for gate in ('profit','loss','both')]
    for side in (1,-1):
        base=make_rule(x,'rsi_slope',True); control=None
        vwap=side*(b.close-o.vwap)>0; rv=(o.rvol>1.5)&(side*o.delta>.1)
        entry=vwap if side==1 else rv
        opposite=side*(b.close-o.vwap)<0
        pressure=(o.rvol>1.5)&(side*o.delta<-.1)
        absorption=(side*o.delta>.15)&(side*(b.close-b.open)<0)
        confirmed=opposite & opposite.shift(1,fill_value=False) & (side*o.cvd_change<0) & x[f'structure_break_{side}']
        def directional(sd):
            body=sd*(b.close-b.open); span=(b.high-b.low).replace(0,np.nan)
            edge=o.session_val if sd==1 else o.session_vah
            extreme=b.low if sd==1 else b.high
            prior=b.low.shift().rolling(5).min() if sd==1 else b.high.shift().rolling(5).max()
            return {
                'stack':o['stack_up' if sd==1 else 'stack_down'].eq(True),
                'value_rejection':(sd*(extreme-edge)<0)&(sd*(b.close-edge)>0),
                'poc':sd*(b.close-o.session_poc)>0,
                'delta_divergence':(sd*(extreme-prior)<0)&(sd*o.cvd_change>0)&(body>0),
                'absorption':(sd*o.delta<-.15)&(body>0)&(o.rvol>1.2),
                'exhaustion':(sd*(extreme-prior)<0)&(sd*o.delta>-.05)&(body>0)&(o.rvol<1),
                'vsa':(o.rvol>1.5)&(body>0)&(body/span>.5),
                'failed_auction':(sd*(extreme-prior)<0)&(sd*(b.close-prior)>0)&(sd*o.delta>0),
                'node_rejection':(sd*(extreme-o.lvn)<0)&(sd*(b.close-o.lvn)>0)&(sd*o.delta>0)}
        favorable=directional(side); adverse=directional(-side)
        for gate,r in policies:
            xx=x.copy(); mask=entry.copy(); policy='minute_fixed'
            if gate=='entry':
                stack=favorable['stack']; cvd=side*o.cvd_change>0; delta=side*o.delta>0; volume=o.rvol>1.5
                adaptive=stack & (cvd | delta) & o.rvol.notna()
                extra={'vwap_only':pd.Series(True,index=b.index),'stack':stack,'cvd':cvd,'delta':delta,'rvol':volume,'stack_cvd':stack&cvd,'stack_rvol':stack&volume,'adaptive':adaptive}[r]
                mask=vwap & extra.fillna(False)
                xx[f'volume_pressure_{side}']=(confirmed if side==1 else pressure).fillna(False)
                policy=('profit' if side==1 else 'both')+':volume'
            elif r=='frozen':
                xx[f'volume_pressure_{side}']=(confirmed if side==1 else pressure).fillna(False); policy=('profit' if side==1 else 'both')+':volume'
            elif gate in ('profit','loss','both'):
                xx[f'volume_pressure_{side}']=((confirmed if r=='confirmed' else adverse[r] & x[f'structure_break_{side}'])&~o.price_quarantined).fillna(False); policy=gate+':volume'
            def rule(row,k):
                ok,why=base(row,k); return bool(ok and mask.iloc[k]),why if not ok else 'orderflow_filter'
            cb=lambda j,e,en,st,ta,sd: replay(m,b,xx,j,e,en,st,ta,sd,policy,fee/10000,slip/10000)
            t,sk=run(b,f,side,'breakout',2,.5,fee/10000,slip/10000,.01,10000,rule,exit_rule=cb)
            key=f'{side}:{gate}:{r}'; t['config']=key; sk['config']=key; trades.append(t); skips.append(sk)
            eq=np.r_[10000,t.equity.to_numpy(float)]; loss=-t.loc[t.pnl<0,'pnl'].sum(); resolved=t.reason.isin(['target','stop']).sum()
            rows.append(dict(config=key,trades=len(t),resolved=resolved,net_pnl=t.pnl.sum(),win_rate_pct=100*(t.pnl>0).mean(),profit_factor=t.loc[t.pnl>0,'pnl'].sum()/loss if loss else np.nan,drawdown_pct=100*max(1-eq/np.maximum.accumulate(eq)),expectancy=t.pnl.mean(),screen='INSUFFICIENT' if resolved<500 else 'REVIEW'))
            trade_comparison=t[['review_id','entry_time','pnl','qty','reason']]
            if control is None: control=trade_comparison.copy()
            else:
                c=control.merge(trade_comparison,on=['review_id','entry_time'],how='outer',suffixes=('_control','_test'),indicator=True); c['config']=key; c['delta_per_unit']=c.pnl_test/c.qty_test-c.pnl_control/c.qty_control; comparisons.append(c)
            progress(len(rows),38)
    return pd.DataFrame(rows),pd.concat(trades),pd.concat(skips),pd.concat(comparisons),audit,o.reset_index()
