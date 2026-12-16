"""Local-only Binance USDT-M perpetual minute history. Never writes production ledger."""
import os
import sqlite3
import time
from pathlib import Path
import pandas as pd
import requests

ASSETS = ("BTC", "ETH", "SOL", "ZEC")
DEFAULT_DB = Path(os.environ.get("BACKTEST_FUTURES_HISTORY_DB", str(Path.home() / "CryptoBacktesting" / "futures_minute_history.sqlite3"))).expanduser()

def download(asset, start, end, db=DEFAULT_DB, progress=None, session=None):
    """UTC epoch bounds, start inclusive/end exclusive. Returns coverage report."""
    if asset not in ASSETS or start % 60 or end % 60 or not start < end:
        raise ValueError("Invalid asset or minute-aligned interval")
    if end > int(time.time()) // 60 * 60:
        raise ValueError("Only closed candles allowed")
    db = Path(db)
    db.parent.mkdir(parents=True, exist_ok=True)
    http = session or requests.Session()
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS futures_candles(asset TEXT, timestamp INTEGER, open REAL, high REAL, low REAL, close REAL, volume REAL, PRIMARY KEY(asset,timestamp))")
        # Count cached rows before allocating per-page timestamp sets or issuing requests.
        cached=conn.execute("SELECT count(*) FROM futures_candles WHERE asset=? AND timestamp>=? AND timestamp<?",(asset,start,end)).fetchone()[0]
        if cached==(end-start)//60:
            if progress: progress(1.0)
            return dict(asset=asset,expected=cached,available=cached,missing=0,complete=True)
        # Find exact missing intervals, without downloading cached futures_candles.
        gaps=[]
        next_minute=start
        for (stamp,) in conn.execute("SELECT timestamp FROM futures_candles WHERE asset=? AND timestamp>=? AND timestamp<? ORDER BY timestamp",(asset,start,end)):
            if stamp>next_minute:
                gaps.append((next_minute,stamp))
            next_minute=max(next_minute,stamp+60)
        if next_minute<end:
            gaps.append((next_minute,end))
        expected=(end-start)//60
        available=cached
        if progress: progress(available/expected)
        for gap_start,gap_end in gaps:
            for cursor in range(gap_start,gap_end,1000*60):
                boundary=min(gap_end,cursor+1000*60)
                for attempt in range(4):
                    try:
                        response = http.get("https://fapi.binance.com/fapi/v1/klines", params=dict(symbol=asset+"USDT",interval="1m",limit=(boundary-cursor)//60,startTime=cursor*1000,endTime=boundary*1000-1),timeout=30)
                        response.raise_for_status()
                        raw = response.json()
                        break
                    except (requests.RequestException, ValueError, KeyError):
                        if attempt == 3: raise
                        time.sleep(2**attempt)
                rows=[]
                for bar in raw:
                    t=int(bar[0])//1000
                    if not cursor<=t<boundary or t%60: continue
                    o,h,l,c,v=map(float,bar[1:6])
                    import math
                    if not all(map(math.isfinite,(o,h,l,c,v))) or not 0<l<=min(o,c)<=max(o,c)<=h or v<0:
                        raise ValueError(f"Invalid candle {asset} {t}")
                    rows.append((asset,t,o,h,l,c,v))
                before=conn.total_changes
                conn.executemany("INSERT OR IGNORE INTO futures_candles VALUES(?,?,?,?,?,?,?)",rows)
                conn.commit()
                available+=conn.total_changes-before
                if progress: progress(min(1.0,available/expected))
                time.sleep(.25)
        count=conn.execute("SELECT count(*) FROM futures_candles WHERE asset=? AND timestamp>=? AND timestamp<?",(asset,start,end)).fetchone()[0]
    expected=(end-start)//60
    return dict(asset=asset,expected=expected,available=count,missing=expected-count,complete=count==expected)

def load(asset,start,end,db=DEFAULT_DB):
    db = Path(db)
    db.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db, timeout=30) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS futures_candles(asset TEXT, timestamp INTEGER, open REAL, high REAL, low REAL, close REAL, volume REAL, PRIMARY KEY(asset,timestamp))")
        data=pd.read_sql_query("SELECT timestamp,open,high,low,close,volume FROM futures_candles WHERE asset=? AND timestamp>=? AND timestamp<? ORDER BY timestamp",conn,params=(asset,start,end))
    if len(data)!=(end-start)//60 or not (data.timestamp.to_numpy()==range(start,end,60)).all():
        raise ValueError("Incomplete minute coverage; backtest blocked")
    return data
