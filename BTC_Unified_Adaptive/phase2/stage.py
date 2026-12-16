import pandas as pd
import numpy as np
from adaptive import scan

def classify(f,b,x):
    start=b.timestamp.searchsorted(f.start)
    end=b.timestamp.searchsorted(f.detected_at)
    before=np.maximum(start-1,0)
    prior=x.trend.to_numpy()[before]
    minor=x.minor_trend.to_numpy()[before]
    f['prior_trend']=np.where(start>0,prior,'insufficient')
    f['prior_minor']=np.where(start>0,minor,'insufficient')
    ranges=x.range174.isin(['range_candidate','compression_candidate','sideways','trend_pause','break_pending']).astype(int).to_numpy()
    total=np.r_[0,ranges.cumsum()]
    f['range_share']=(total[end]-total[start])/np.maximum(end-start,1)
    f['formation_range']=x.range174.to_numpy()[np.maximum(end-1,0)]
    f['height_atr']=(f.upper-f.lower)/f.atr
    def assess(r):
        name=r.pattern
        direction='bullish' if r.side==1 else 'bearish'
        opposite='bearish' if r.side==1 else 'bullish'
        con=r.range_share>=.5 or r.formation_range in ('range_candidate','compression_candidate','sideways','break_pending')
        evidence='major' if r.prior_trend==opposite else 'minor' if r.prior_minor==opposite else ''
        if name in ('Double Top','Double Bottom','Triple Top','Triple Bottom','Head and Shoulders','Inverse Head and Shoulders','Rounded Top','Rounded Bottom','Diamond Top','Diamond Bottom'):
            group='reversal'; ok=bool(evidence);reason=evidence+' prior trend' if ok else 'no opposing prior trend'
        elif 'Flag' in name or 'Pennant' in name or 'Cup and Handle' in name:
            group='continuation'
            ok=r.prior_trend==direction or r.prior_minor==direction or (r.trend15==direction and r.trend60==direction)
            reason='direction supported' if ok else 'continuation unsupported'
        elif name in ('Accumulation Breakout','Distribution Breakdown','Volatility Compression and Expansion','Consolidation Fakeout'):
            group='range event';ok=con;reason='range evidence' if ok else 'no range evidence'
        elif name in ('Liquidity Sweep Reversal','Rejection Without Sweep','Bear Trap','Bull Trap'):
            group='rejection';ok=con or bool(evidence);reason='range or prior move' if ok else 'no rejection context'
        elif 'Flip' in name:
            group='flip';ok=con or direction in (r.trend15,r.trend60);reason='range or direction' if ok else 'unsupported flip'
        elif name in ('Equal Highs','Equal Lows'):
            group='liquidity';ok=False;reason='reference level only'
        else:
            group='bilateral' if not r.side else 'context dependent'
            ok=False;reason='watch for confirmed break' if con or evidence or direction==r.trend15 else 'context mismatch'
        if r.height_atr<1:ok=False;reason='formation below one ATR'
        return group,ok,reason
    rows=[assess(r) for r in f.itertuples()]
    f[['family','eligible','reason']]=pd.DataFrame(rows,columns=['family','eligible','reason'],index=f.index)
    return f

def run(out,src):
    b=pd.read_csv(src/'price15.csv')
    b['timestamp']=pd.to_datetime(b.utc_close,utc=True)
    frames={}
    for tf in (15,60,240):
        x=pd.read_csv(src/f'bars__{tf}_Q143_quality.csv')
        x.timestamp=pd.to_datetime(x.timestamp,utc=True)
        frames[tf]=x
    x=frames[15]
    if not b.timestamp.equals(x.timestamp) or not np.allclose(b.close,x.close):raise ValueError('Phase 1 candle mismatch')
    parts=[]
    for scale in ['micro','minor','major']:
        for side in ['high','low']:b['micro_'+side+'_price']=x[scale+'_'+side+'_price']
        parts.append(scan(b,scale))
    f=pd.concat(parts,ignore_index=True).sort_values('detected_at',kind='stable').drop_duplicates(['pattern','side','start','end']).reset_index(drop=True)
    f['review_id']=f.index+1
    for tf,x in frames.items():
        data=x[['timestamp','trend','dow','consensus176','movement']].add_suffix(str(tf))
        f=pd.merge_asof(f,data,left_on='detected_at',right_on='timestamp'+str(tf),direction='backward')
        if (f['timestamp'+str(tf)]>f.detected_at).any():raise ValueError('Future context')
    f=classify(f,b,frames[15])
    f['context_status']=f.reason
    f['context_direction']=f.trend240
    f['context_regime']=f.movement60
    from breaks import follow
    events=follow(b,f)
    events.to_csv(out/"setups.csv",index=False)
    f.to_csv(out/'patterns.csv',index=False)
    f.groupby('pattern').agg(candidates=('review_id','size'),eligible=('eligible','sum'),median_span=('span_bars','median')).assign(setups=events.pattern.value_counts()).fillna(0).to_csv(out/'counts.csv')
    print(len(f),'pattern candidates',f.eligible.sum(),'eligible')
