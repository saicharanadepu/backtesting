from pathlib import Path
import pandas as pd
import sample
def run(out,files):
    if files:
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp)/'minutes.csv'
            sample.combine(files,src)
            f=pd.read_csv(src,index_col=0)
        f.index=pd.to_datetime(f.index,utc=True)
        import numpy as np
        if not np.isfinite(f.values).all() or (f.low<=0).any() or (f.volume<0).any() or (f.high<f[['open','close','low']].max(axis=1)).any() or (f.low>f[['open','close']].min(axis=1)).any():raise ValueError('Invalid OHLCV')
        data={tf:sample.engine.aggregate(f,tf) for tf in (240,60,15,5)}
        if len(data[240])<400:raise ValueError('Need 400 complete 4H bars')
    else:
        x=pd.read_csv(Path(__file__).parent/'evidence/price15.csv',index_col=0)
        x.index=pd.to_datetime(x.index,utc=True)
        data={n:x.resample(f'{n}min',closed='right',label='right').agg(dict(open='first',high='max',low='min',close='last',volume='sum')) for n in (240,60)}
        data[15]=x
    with pd.option_context('mode.copy_on_write',True):sample.engine.run(data,out)
    if not pd.read_csv(out/'issues.csv').empty:raise ValueError('Phase 1 audit failed')
    data[15].to_csv(out/'price15.csv',index_label='utc_close')
