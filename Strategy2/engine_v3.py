import argparse, json, zipfile
from pathlib import Path
import numpy as np
import pandas as pd
import optuna
from numba import njit
from sklearn.ensemble import HistGradientBoostingClassifier

COLUMNS=['timestamp','open','high','low','close','volume']
FEATS=['ret1','ret4','ema_gap','rvol','atr_pct','sweep_low','sweep_high','fvg_up','fvg_down','htf_up','break_up','break_down']


def read_archive(path):
    with zipfile.ZipFile(path) as z:
        names=[n for n in z.namelist() if n.lower().endswith('.csv')]
        if not names: return pd.DataFrame(columns=COLUMNS)
        a=pd.read_csv(z.open(names[0]),header=None,usecols=range(6),names=COLUMNS,low_memory=False)
    for c in COLUMNS: a[c]=pd.to_numeric(a[c],errors='coerce')
    a=a.dropna(subset=COLUMNS)
    if a.empty: return a
    ts=a.timestamp.to_numpy(dtype=np.float64)
    ts=np.where(ts>1e14,ts/1000,ts)
    a.index=pd.to_datetime(ts,unit='ms',utc=True)
    return a[COLUMNS[1:]].sort_index()


def load_data(root, cache, rebuild=False):
    cache=Path(cache)
    if cache.exists() and not rebuild:
        print('Reading cached 1m data:',cache,flush=True)
        return pd.read_parquet(cache)
    files=sorted(Path(root).rglob('BTCUSDT-1m-*.zip'))
    if not files: raise FileNotFoundError('No BTCUSDT-1m-*.zip under '+str(root))
    print('Found',len(files),'ZIP archives',flush=True)
    pieces=[]
    for k,p in enumerate(files):
        a=read_archive(p)
        if not a.empty: pieces.append(a)
        if (k+1)%250==0: print('Loaded',k+1,'/',len(files),flush=True)
    if not pieces: raise ValueError('Archives contain no readable candles')
    x=pd.concat(pieces).sort_index()
    x=x[~x.index.duplicated(keep='last')]
    x=x[(x.index>='2020-01-01')&(x.index<'2026-11-03')]
    if len(x)<10000: raise ValueError('Too few 1m candles')
    gaps=(x.index.to_series().diff().dropna()!=pd.Timedelta(minutes=1)).sum()
    print('1m rows:',len(x),'missing/discontinuous intervals:',int(gaps),flush=True)
    cache.parent.mkdir(parents=True,exist_ok=True)
    x.to_parquet(cache,compression='zstd')
    return x


def bars15(m):
    grouped=m.resample('15min',label='left',closed='left')
    a=grouped.agg({'open':'first','high':'max','low':'min','close':'last','volume':'sum'})
    n=grouped['close'].count()
    a=a[n==15].dropna()
    return a


def features(a):
    x=a.copy()
    prev=x.close.shift(1)
    tr=pd.concat([(x.high-x.low),(x.high-prev).abs(),(x.low-prev).abs()],axis=1).max(axis=1)
    x['atr']=tr.ewm(alpha=1/14,adjust=False).mean()
    e20=x.close.ewm(span=20,adjust=False).mean()
    e50=x.close.ewm(span=50,adjust=False).mean()
    x['ema_gap']=e20/e50-1
    x['ret1']=x.close.pct_change()
    x['ret4']=x.close.pct_change(4)
    x['rvol']=x.volume/x.volume.rolling(40).mean()
    x['atr_pct']=x.atr/x.close
    lo=x.low.shift(1).rolling(12).min()
    hi=x.high.shift(1).rolling(12).max()
    x['sweep_low']=((x.low<lo)&(x.close>lo)).astype(int)
    x['sweep_high']=((x.high>hi)&(x.close<hi)).astype(int)
    x['break_up']=(x.close>hi).astype(int)
    x['break_down']=(x.close<lo).astype(int)
    x['fvg_up']=(x.low>x.high.shift(2)).astype(int)
    x['fvg_down']=(x.high<x.low.shift(2)).astype(int)
    # 4H bar ending at 04:00 is available to the 15m bar starting at 04:00.
    h=x.close.resample('4h',label='right',closed='left').last().dropna()
    ht=(h.ewm(span=20,adjust=False).mean()>h.ewm(span=50,adjust=False).mean()).astype(float)
    x['htf_up']=ht.reindex(x.index,method='ffill')
    future=x.close.shift(-4)/x.close-1
    x['label']=np.where(future.isna(),np.nan,(future>0).astype(float))
    x=x.replace([np.inf,-np.inf],np.nan).dropna(subset=FEATS+['atr'])
    return x


@njit(cache=True)
def simulate(op,hi,lo,cl,atr,ema,rvol,slo,shi,fup,fdn,ht,bup,bdn,prob,
             buy_p,sell_p,minvol,minema,need_sweep,need_fvg,need_break,
             atr_mult,rr,cooldown,lev,fee,slip,maxhold):
    cash=10000.0; side=0; entry=stop=target=qty=0.0
    entry_fee=0.0; opened=-1; last_exit=-100000
    trades=0; wins=0; gw=0.0; gl=0.0
    peak=10000.0; dd=0.0
    n=len(op)
    equity=np.empty(n,dtype=np.float64)
    signals=np.zeros(n,dtype=np.int8)
    pnls=np.zeros(n,dtype=np.float64)
    equity[0]=cash
    for i in range(1,n):
        # Entry is decided using the previous completed 15m candle.
        # A new entry is filled at current open, and its stop/target can hit within current bar.
        if side==0 and i-last_exit>=cooldown and cash>0:
            j=i-1
            bull=(ema[j]>minema and ht[j]==1 and rvol[j]>=minvol
                  and slo[j]>=need_sweep and fup[j]>=need_fvg
                  and bup[j]>=need_break and prob[j]>=buy_p)
            bear=(ema[j]<-minema and ht[j]==0 and rvol[j]>=minvol
                  and shi[j]>=need_sweep and fdn[j]>=need_fvg
                  and bdn[j]>=need_break and prob[j]<=1-sell_p)
            direction=1 if bull else (-1 if bear else 0)
            if direction!=0:
                ep=op[i]*(1+direction*slip)
                dist=max(atr[j]*atr_mult,ep*0.001)
                amount=min((cash*0.01)/(dist+ep*(2*fee+2*slip)),cash*lev/ep)
                if amount>0:
                    side=direction;entry=ep;qty=amount
                    stop=ep-direction*dist
                    target=ep+direction*dist*rr
                    entry_fee=qty*ep*fee
                    cash-=entry_fee
                    opened=i;signals[i]=direction
        if side!=0:
            exitprice=0.0
            if side==1:
                # Conservative assumption if both touched: stop wins.
                if lo[i]<=stop: exitprice=min(op[i],stop)
                elif hi[i]>=target: exitprice=target
            else:
                if hi[i]>=stop: exitprice=max(op[i],stop)
                elif lo[i]<=target: exitprice=target
            if exitprice==0 and i-opened>=maxhold:
                exitprice=cl[i]
            if exitprice!=0:
                exitprice*=1-side*slip
                pnl=side*qty*(exitprice-entry)-qty*exitprice*fee
                cash+=pnl
                net=pnl-entry_fee
                pnls[i]=net;trades+=1
                if net>0: wins+=1;gw+=net
                else: gl-=net
                side=0;last_exit=i
        mark=cash+(side*qty*(cl[i]-entry) if side!=0 else 0.0)
        equity[i]=mark
        if mark>peak: peak=mark
        if peak>0: dd=max(dd,1-mark/peak)
        if mark<=0:
            equity[i:]=0.0
            break
    if side!=0 and cash>0:
        ep=cl[-1]*(1-side*slip)
        pnl=side*qty*(ep-entry)-qty*ep*fee
        cash+=pnl
        net=pnl-entry_fee
        pnls[-1]+=net;trades+=1
        if net>0: wins+=1;gw+=net
        else: gl-=net
        equity[-1]=cash
    pf=gw/gl if gl>0 else (10.0 if gw>0 else 0.0)
    return cash,dd,trades,wins/trades if trades else 0.0,pf,equity,signals,pnls


def run(x,prob,p,details=False):
    def a(c):return np.ascontiguousarray(x[c].to_numpy(dtype=np.float64))
    res=simulate(a('open'),a('high'),a('low'),a('close'),a('atr'),a('ema_gap'),
                 a('rvol'),a('sweep_low'),a('sweep_high'),a('fvg_up'),a('fvg_down'),
                 a('htf_up'),a('break_up'),a('break_down'),np.ascontiguousarray(prob,dtype=np.float64),
                 p['buy_p'],p['sell_p'],p['rvol'],p['ema'],p['sweep'],p['fvg'],p['breakout'],
                 p['atr_mult'],p['rr'],p['cooldown'],p['leverage'],p['fee_bps']/10000,
                 p['slip_bps']/10000,p['maxhold'])
    if details:return res
    final,dd,n,wr,pf=res[:5]
    if n<20:return -10.0
    return np.log(max(final,1)/10000)-2.5*dd


def fit(train):
    train=train.dropna(subset=['label'])
    if train.label.nunique()!=2:raise ValueError('Training data lacks both label classes')
    model=HistGradientBoostingClassifier(max_iter=100,max_leaf_nodes=15,l2_regularization=10,random_state=42)
    model.fit(train[FEATS],train.label.astype(int))
    return model


def sample(trial,args):
    return {'buy_p':trial.suggest_float('buy_p',0.50,0.70),
            'sell_p':trial.suggest_float('sell_p',0.50,0.70),
            'rvol':trial.suggest_float('rvol',0.5,2.0),
            'ema':trial.suggest_float('ema',0.0,0.004),
            'sweep':trial.suggest_int('sweep',0,1),
            'fvg':trial.suggest_int('fvg',0,1),
            'breakout':trial.suggest_int('breakout',0,1),
            'atr_mult':trial.suggest_float('atr_mult',1,3),
            'rr':trial.suggest_float('rr',1.25,3.5),
            'cooldown':trial.suggest_int('cooldown',2,16),
            'leverage':trial.suggest_float('leverage',1,3),
            'maxhold':trial.suggest_int('maxhold',8,96),
            'fee_bps':args.fee_bps,'slip_bps':args.slip_bps}


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--data',required=True)
    ap.add_argument('--cache',default='cache/btc_1m.parquet')
    ap.add_argument('--rebuild-cache',action='store_true')
    ap.add_argument('--trials',type=int,default=100)
    ap.add_argument('--fee-bps',type=float,default=5)
    ap.add_argument('--slip-bps',type=float,default=2)
    ap.add_argument('--out',default='results_v3')
    args=ap.parse_args()
    if not 1<=args.trials<=100000:raise ValueError('trials must be 1..100000')
    raw=load_data(args.data,args.cache,args.rebuild_cache)
    x=features(bars15(raw))
    print('15m usable rows:',len(x),'range:',x.index.min(),x.index.max(),flush=True)
    folds=[('2020-01-01','2023-01-01','2024-01-01','2025-01-01'),
           ('2020-01-01','2024-01-01','2025-01-01','2026-01-01')]
    out=Path(args.out);out.mkdir(parents=True,exist_ok=True)
    reports=[];equities=[];signals=[];trials=[]
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    for fi,(start,train_end,val_end,test_end) in enumerate(folds,1):
        train=x[(x.index>=start)&(x.index<train_end)].iloc[:-4]
        val=x[(x.index>=train_end)&(x.index<val_end)]
        test=x[(x.index>=val_end)&(x.index<test_end)]
        if min(len(train),len(val),len(test))<500:
            print('Skipping incomplete fold',fi)
            continue
        print('Fold',fi,'train/val/test',len(train),len(val),len(test),flush=True)
        model=fit(train)
        pv=model.predict_proba(val[FEATS])[:,1]
        pt=model.predict_proba(test[FEATS])[:,1]
        study=optuna.create_study(direction='maximize',sampler=optuna.samplers.TPESampler(seed=42+fi))
        study.optimize(lambda t:run(val,pv,sample(t,args)),n_trials=args.trials,show_progress_bar=True)
        best={**study.best_params,'fee_bps':args.fee_bps,'slip_bps':args.slip_bps}
        result=run(test,pt,best,details=True)
        final,dd,n,wr,pf,eq,sig,pnl=result
        reports.append({'fold':fi,'train_end':train_end,'validation_end':val_end,'test_end':test_end,
                        'final_equity':float(final),'return_pct':float(100*(final/10000-1)),
                        'max_drawdown_pct':float(dd*100),'trades':int(n),'win_rate_pct':float(wr*100),
                        'profit_factor':float(pf),'best_params':best})
        equities.append(pd.DataFrame({'time':test.index,'fold':fi,'equity':eq}))
        signals.append(pd.DataFrame({'time':test.index,'fold':fi,'close':test.close.to_numpy(),
                                     'decision':np.where(sig==1,'BUY',np.where(sig==-1,'SHORT','NO TRADE')),
                                     'prob_up':pt,'realized_pnl':pnl}))
        tt=study.trials_dataframe();tt['fold']=fi;trials.append(tt)
        print('Fold',fi,'result:',reports[-1],flush=True)
    if not reports:raise ValueError('No complete walk-forward folds; check coverage')
    pd.DataFrame([{k:v for k,v in r.items() if k!='best_params'} for r in reports]).to_csv(out/'folds.csv',index=False)
    pd.concat(equities).to_csv(out/'equity.csv',index=False)
    pd.concat(signals).to_csv(out/'signals.csv',index=False)
    pd.concat(trials).to_csv(out/'trials.csv',index=False)
    (out/'summary.json').write_text(json.dumps({'folds':reports,'warnings':[
        'Experimental: 15m stop/target fills, not yet 1m execution.',
        'No funding, liquidation, or maintenance margin tiers.',
        'Only two walk-forward folds; 2026 reserved as final untouched holdout.',
        'No live trading or guaranteed profitability.']},indent=2))
    print('Saved:',out.resolve())

if __name__=='__main__':main()
