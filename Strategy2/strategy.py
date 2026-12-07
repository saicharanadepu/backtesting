import argparse
import json
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

COLS = ['time', 'open', 'high', 'low', 'close', 'volume']


def load_15m(folder, cache):
    if cache.exists():
        return pd.read_parquet(cache)
    files = sorted(folder.rglob('BTCUSDT-1m-*.zip'))
    if not files:
        raise FileNotFoundError(f'No BTCUSDT-1m-*.zip files found under {folder}')
    frames = []
    for k, file in enumerate(files, 1):
        with zipfile.ZipFile(file) as z:
            csvs = [n for n in z.namelist() if n.endswith('.csv')]
            if not csvs:
                continue
            with z.open(csvs[0]) as f:
                d = pd.read_csv(f, header=None, usecols=range(6), names=COLS, dtype=str)
        d['time'] = pd.to_numeric(d['time'], errors='coerce')
        d = d.dropna(subset=['time'])
        if d.empty:
            continue
        unit = 'us' if d['time'].median() > 1e14 else 'ms'
        d['time'] = pd.to_datetime(d['time'], unit=unit, utc=True, errors='coerce')
        for c in COLS[1:]:
            d[c] = pd.to_numeric(d[c], errors='coerce')
        d = d.dropna(subset=COLS)
        d = d.set_index('time').sort_index()
        frames.append(d)
        if k % 100 == 0:
            print(f'Loaded {k}/{len(files)} ZIP files', flush=True)
    if not frames:
        raise ValueError('No usable candles found')
    raw = pd.concat(frames).sort_index()
    raw = raw[~raw.index.duplicated(keep='last')]
    agg = raw.resample('15min', label='left', closed='left').agg({'open':'first','high':'max','low':'min','close':'last','volume':'sum'})
    counts = raw['close'].resample('15min', label='left', closed='left').count()
    d = agg.loc[counts == 15].dropna().copy()
    cache.parent.mkdir(parents=True, exist_ok=True)
    d.to_parquet(cache)
    print(f'Cached {len(d):,} complete 15m bars at {cache}')
    return d


def pivots(d, strength):
    h = d.high.to_numpy()
    l = d.low.to_numpy()
    ph = np.full(len(d), np.nan)
    pl = np.full(len(d), np.nan)
    for i in range(strength, len(d)-strength):
        if h[i] > max(h[i-strength:i]) and h[i] >= max(h[i+1:i+strength+1]):
            ph[i+strength] = h[i]
        if l[i] < min(l[i-strength:i]) and l[i] <= min(l[i+1:i+strength+1]):
            pl[i+strength] = l[i]
    return pd.Series(ph,index=d.index).ffill(), pd.Series(pl,index=d.index).ffill()


def indicators(d, strength, ema_fast, ema_slow):
    d = d.copy()
    prev_close = d.close.shift(1)
    tr = pd.concat([d.high-d.low,(d.high-prev_close).abs(),(d.low-prev_close).abs()],axis=1).max(axis=1)
    d['atr'] = tr.ewm(alpha=1/14,adjust=False).mean()
    d['swing_high'], d['swing_low'] = pivots(d,strength)
    # 4H bars are labeled at their close; forward fill only completed bars.
    htf = d.resample('4h', label='right', closed='left').agg({'close':'last'})
    htf['fast'] = htf.close.ewm(span=ema_fast,adjust=False).mean()
    htf['slow'] = htf.close.ewm(span=ema_slow,adjust=False).mean()
    htf['trend'] = np.where(htf.fast > htf.slow,1,np.where(htf.fast < htf.slow,-1,0))
    # Current 15m bar starts before its own close; HTF value at time t is from bar completed at t.
    d['htf_trend'] = htf['trend'].reindex(d.index,method='ffill').fillna(0).astype(int)
    return d


def backtest(d, args):
    cash = float(args.capital)
    peak = cash
    maxdd = 0.0
    trades = []
    equity = []
    position = None
    state = 0
    sweep_bar = -1
    sweep_extreme = np.nan
    break_level = np.nan
    ob_top = np.nan
    ob_bottom = np.nan
    mss_bar = -1
    fee = args.fee_bps/10000
    slip = args.slip_bps/10000
    idx = d.index
    a = d[['open','high','low','close','atr','swing_high','swing_low','htf_trend']].to_numpy()
    for i in range(1,len(a)):
        o,h,l,c,atr,sh,sl,trend = a[i]
        po,ph,pl,pc,patr,psh,psl,ptrend = a[i-1]
        t = idx[i]
        # At this bar's open, execute a signal generated at the previous bar close.
        if position is not None and position['pending']:
            side = position['side']
            entry = o*(1+side*slip)
            stop = position['stop']
            risk_dist = abs(entry-stop)
            if risk_dist <= 0 or (side==1 and stop>=entry) or (side==-1 and stop<=entry):
                position = None
            else:
                unit_risk = risk_dist + entry*fee + stop*fee + entry*slip + stop*slip
                qty = min(cash*args.risk/unit_risk, cash*args.leverage/entry)
                if qty <= 0:
                    position = None
                else:
                    entry_fee = qty*entry*fee
                    cash -= entry_fee
                    position.update({'pending':False,'entry':entry,'qty':qty,'entry_fee':entry_fee,
                                     'target':entry+side*risk_dist*args.rr,'entry_time':str(t)})
        if position is not None and not position['pending']:
            p = position
            side = p['side']
            hit_stop = l<=p['stop'] if side==1 else h>=p['stop']
            hit_target = h>=p['target'] if side==1 else l<=p['target']
            if hit_stop or hit_target:
                # Conservative stop-first if both reached in the same 15m candle.
                exit_ref = p['stop'] if hit_stop else p['target']
                # Gap through stop: worse of stop and opening price.
                if hit_stop:
                    exit_ref = min(exit_ref,o) if side==1 else max(exit_ref,o)
                exit_px = exit_ref*(1-side*slip)
                exit_fee = p['qty']*exit_px*fee
                gross = side*(exit_px-p['entry'])*p['qty']
                cash += gross-exit_fee
                pnl = gross-p['entry_fee']-exit_fee
                trades.append({'entry_time':p['entry_time'],'exit_time':str(t),'side':'BUY' if side==1 else 'SHORT',
                               'entry':p['entry'],'stop':p['stop'],'target':p['target'],'exit':exit_px,
                               'qty':p['qty'],'net_pnl':pnl,'reason':'STOP' if hit_stop else 'TARGET',
                               'equity_after':cash})
                position = None
        # Use only previously confirmed swing levels for sweeps.
        bull_sweep = np.isfinite(psl) and np.isfinite(psh) and l<psl and c>psl
        bear_sweep = np.isfinite(psh) and np.isfinite(psl) and h>psh and c<psh
        if position is None:
            if bull_sweep and trend==1:
                state=1; sweep_bar=i; sweep_extreme=l; break_level=psh
            elif bear_sweep and trend==-1:
                state=-1; sweep_bar=i; sweep_extreme=h; break_level=psl
            if abs(state)==1 and i-sweep_bar>args.sweep_expiry:
                state=0
            body=abs(c-o)
            if state==1 and i>sweep_bar and c>break_level and c>o and body>=args.displacement*atr:
                for j in range(i-1,max(-1,i-args.ob_lookback-1),-1):
                    if a[j,3]<a[j,0]:
                        ob_top=a[j,1]; ob_bottom=a[j,2]; break
                else:
                    ob_top=np.nan
                if np.isfinite(ob_top) and ob_top-ob_bottom<=args.max_ob_atr*atr:
                    state=2; mss_bar=i
                else: state=0
            elif state==-1 and i>sweep_bar and c<break_level and c<o and body>=args.displacement*atr:
                for j in range(i-1,max(-1,i-args.ob_lookback-1),-1):
                    if a[j,3]>a[j,0]:
                        ob_top=a[j,1]; ob_bottom=a[j,2]; break
                else:
                    ob_top=np.nan
                if np.isfinite(ob_top) and ob_top-ob_bottom<=args.max_ob_atr*atr:
                    state=-2; mss_bar=i
                else: state=0
            if abs(state)==2 and i-mss_bar>args.retest_expiry:
                state=0
            if state==2:
                if c<ob_bottom or trend!=1: state=0
                elif i>mss_bar and l<=ob_top and h>=ob_bottom and c>o and c>ob_top:
                    stop=min(ob_bottom,sweep_extreme)-args.stop_atr*atr
                    position={'pending':True,'side':1,'stop':stop}
                    state=0
            elif state==-2:
                if c>ob_top or trend!=-1: state=0
                elif i>mss_bar and h>=ob_bottom and l<=ob_top and c<o and c<ob_bottom:
                    stop=max(ob_top,sweep_extreme)+args.stop_atr*atr
                    position={'pending':True,'side':-1,'stop':stop}
                    state=0
        unreal=0.0
        if position is not None and not position['pending']:
            unreal=position['side']*(c-position['entry'])*position['qty']
        eq=cash+unreal
        peak=max(peak,eq)
        maxdd=max(maxdd,(peak-eq)/peak)
        equity.append({'time':str(t),'equity':eq})
    if position is not None and not position['pending']:
        p=position
        exit_px=float(a[-1,3])*(1-p['side']*slip)
        exit_fee=p['qty']*exit_px*fee
        gross=p['side']*(exit_px-p['entry'])*p['qty']
        cash+=gross-exit_fee
        trades.append({'entry_time':p['entry_time'],'exit_time':str(idx[-1]),'side':'BUY' if p['side']==1 else 'SHORT',
                       'entry':p['entry'],'stop':p['stop'],'target':p['target'],'exit':exit_px,
                       'qty':p['qty'],'net_pnl':gross-p['entry_fee']-exit_fee,'reason':'END', 'equity_after':cash})
    ts=pd.DataFrame(trades)
    wins=ts.net_pnl[ts.net_pnl>0].sum() if len(ts) else 0
    losses=-ts.net_pnl[ts.net_pnl<0].sum() if len(ts) else 0
    summary={'starting_capital':args.capital,'final_equity':round(cash,2),'net_profit':round(cash-args.capital,2),
             'return_pct':round((cash/args.capital-1)*100,2),'max_drawdown_pct':round(maxdd*100,2),
             'trades':len(ts),'wins':int((ts.net_pnl>0).sum()) if len(ts) else 0,
             'win_rate_pct':round(100*(ts.net_pnl>0).mean(),2) if len(ts) else 0,
             'profit_factor':round(wins/losses,3) if losses>0 else None,
             'buy_trades':int((ts.side=='BUY').sum()) if len(ts) else 0,
             'short_trades':int((ts.side=='SHORT').sum()) if len(ts) else 0,
             'limitations':'15m OHLC execution; conservative stop-first; no funding, liquidation, maintenance margin or 1m intrabar fills. Single historical run, not walk-forward.'}
    return ts,pd.DataFrame(equity),summary


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--data',type=Path,required=True)
    p.add_argument('--capital',type=float,default=10000)
    p.add_argument('--risk',type=float,default=.01)
    p.add_argument('--leverage',type=float,default=2)
    p.add_argument('--rr',type=float,default=2)
    p.add_argument('--fee-bps',type=float,default=5)
    p.add_argument('--slip-bps',type=float,default=2)
    p.add_argument('--pivot',type=int,default=4)
    p.add_argument('--sweep-expiry',type=int,default=20)
    p.add_argument('--retest-expiry',type=int,default=30)
    p.add_argument('--ob-lookback',type=int,default=12)
    p.add_argument('--displacement',type=float,default=.8)
    p.add_argument('--max-ob-atr',type=float,default=3)
    p.add_argument('--stop-atr',type=float,default=.15)
    p.add_argument('--ema-fast',type=int,default=20)
    p.add_argument('--ema-slow',type=int,default=50)
    p.add_argument('--start',default='2025-01-01')
    p.add_argument('--end',default='2026-11-03')
    p.add_argument('--output',type=Path,default=Path('results_strategy'))
    args=p.parse_args()
    if not args.data.exists():
        p.error(f'Data folder does not exist: {args.data}')
    if args.capital<=0 or not 0<args.risk<=.05 or args.leverage<=0 or args.rr<=0:
        p.error('Invalid capital, risk, leverage or RR')
    d=load_15m(args.data,Path('cache/btc15m_strategy.parquet'))
    d=indicators(d,args.pivot,args.ema_fast,args.ema_slow)
    d=d.loc[(d.index>=pd.Timestamp(args.start,tz='UTC'))&(d.index<pd.Timestamp(args.end,tz='UTC'))].copy()
    if len(d)<100: raise ValueError('Too few candles in requested date range')
    print(f'Backtesting {len(d):,} 15m bars: {d.index[0]} to {d.index[-1]}')
    trades,equity,summary=backtest(d,args)
    args.output.mkdir(parents=True,exist_ok=True)
    trades.to_csv(args.output/'trades.csv',index=False)
    equity.to_csv(args.output/'equity.csv',index=False)
    (args.output/'summary.json').write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary,indent=2))
    print('Saved results to:',args.output.resolve())

if __name__=='__main__':
    main()
