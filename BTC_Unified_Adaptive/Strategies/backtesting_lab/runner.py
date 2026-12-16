"""Local BTC backtest runner. Uses selected-asset candles only; no ledger writes."""
import json, sqlite3
from pathlib import Path
import pandas as pd
from smc_monitor import advance, MODELS, detect, strategy_id, FRAMES
from backtesting_lab.context import build_context, closed_context
from adaptive_smc_rsi import VARIANTS, confirmations
from btc_reversal import structure_bias, alignment
from liquidity_exits import plan_exits

DEFAULT_RESULTS=Path.home()/"CryptoBacktesting"/"btc_results.sqlite3"

def run_batch(data, model, *, start, end, limit=50, variant=None, liquidity=False,
              db=DEFAULT_RESULTS, progress=None, prepared_context=None,
              signal_cache=None, timeframe="1M", confirmation_frames=(), direction="Both"):
    if (liquidity and variant is None) or variant not in (None,*VARIANTS) or model not in MODELS or not 1<=limit<=500 or start>=end:
        raise ValueError("Invalid batch settings")
    if direction not in ("Both","BUY","SELL"): raise ValueError("Invalid direction")
    if timeframe not in FRAMES: raise ValueError("Unsupported timeframe")
    step=FRAMES[timeframe]
    confirmation_frames=tuple(sorted(set(confirmation_frames),key=lambda k:FRAMES.get(k,0)))
    if any(k not in FRAMES or FRAMES[k]<=step for k in confirmation_frames):
        raise ValueError("Confirmation frames must be higher than entry timeframe")
    offset=345600 if timeframe=="1W" else 0
    start=((start-offset+step-1)//step)*step+offset
    end=((end-offset)//step)*step+offset
    if start>=end: raise ValueError("No complete execution candles in date range")
    d=data.sort_values("timestamp").reset_index(drop=True)
    if d.empty or not d.timestamp.diff().dropna().eq(60).all():
        raise ValueError("Incomplete minute coverage")
    if int(d.timestamp.iloc[0])>start-99*step or int(d.timestamp.iloc[-1])<end-60:
        raise ValueError("Missing warmup or requested history")
    db=Path(db); db.parent.mkdir(parents=True,exist_ok=True)
    context=build_context(d) if prepared_context is None else prepared_context
    if step>60: d=context[timeframe].reset_index(drop=True)
    if variant or liquidity:
        initial_context=closed_context(context,start)
        if any(len(frame)<20 for frame in initial_context.values()):
            raise ValueError("Insufficient higher-timeframe warmup: require 20 complete candles per timeframe")
    if confirmation_frames and any(len(closed_context(context,start)[k])<20 for k in confirmation_frames):
        raise ValueError("Insufficient closed confirmation history")
    sid=strategy_id(model)+(":"+variant if variant else "")+(":LIQ" if liquidity else "")
    suffix="warm-v6-no-peer:"+",".join(confirmation_frames) if confirmation_frames else "warm-v6-no-peer"
    suffix += ":"+direction
    key=f"BTC:{timeframe}:{sid}:{start}:{end}:{suffix}"
    with sqlite3.connect(db,timeout=30) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS state (scope TEXT PRIMARY KEY, payload TEXT NOT NULL)")
        conn.execute("BEGIN IMMEDIATE")
        saved=conn.execute("SELECT payload FROM state WHERE scope=?",(key,)).fetchone()
        state=json.loads(saved[0]) if saved else dict(cursor=start-step,active=None,trades=[],batches=[])
        completed=sum(x["status"] in ("SL","TP2") for x in state["trades"])
        remaining=max(0,500-completed)
        if not state.get("pending_batch") and (remaining==0 or state["cursor"]>=end-step):
            return dict(strategy=sid,batch=[],cumulative=state["trades"],active=state["active"],resolved=0,exhausted=state["cursor"]>=end-step,target_reached=remaining==0)
        limit=min(limit,remaining); pending=state.get("pending_batch")
        if pending: initial=pending["first"]; limit=pending["limit"]
        else:
            initial=len(state["trades"]); state["pending_batch"]=dict(first=initial,limit=limit)
        resolved=sum(x["status"] in ("SL","TP2") for x in state["trades"][initial:]); completed-=resolved
        def checkpoint():
            payload=json.dumps(state,allow_nan=False)
            conn.execute("INSERT OR REPLACE INTO state VALUES (?,?)",(key,payload)); conn.commit(); conn.execute("BEGIN IMMEDIATE")
            current=conn.execute("SELECT payload FROM state WHERE scope=?",(key,)).fetchone()
            if current is None or current[0]!=payload: raise RuntimeError("Checkpoint changed concurrently; retry execution.")
        first_index=int(d.timestamp.searchsorted(max(start,state["cursor"]+step)))
        for i,bar in enumerate(d.iloc[first_index:].itertuples(index=False),start=first_index):
            t=int(bar.timestamp)
            if t<=state["cursor"] or t<start: continue
            if t>=end: break
            row=state["active"]
            if row:
                advance(row,bar,step)
                if row["status"]!="PENDING":
                    state["trades"].append(row); resolved+=row["status"] in ("SL","TP2"); state["active"]=None
            state["cursor"]=t
            if resolved>=limit: break
            if state["active"] is None and i>=99:
                window=d.iloc[max(0,i-499):i+1].reset_index(drop=True)
                closed=closed_context(context,t+step)
                higher=[k for k in FRAMES if FRAMES[k]>step]
                htf=closed.get(higher[0]) if higher else None
                biases=None
                for side in ((1,) if direction=="BUY" else (-1,) if direction=="SELL" else (1,-1)):
                    ck=(timeframe,model,t,side)
                    if signal_cache is not None and ck in signal_cache: out=signal_cache[ck]
                    else:
                        out=detect(window,side,model,htf)
                        if signal_cache is not None: signal_cache[ck]=out
                    if "Reference entry" not in out: continue
                    if confirmation_frames:
                        if biases is None: biases={k:structure_bias(v) for k,v in closed.items()}
                        if alignment(timeframe,out["Direction"],{k:biases[k] for k in confirmation_frames})!="HTF aligned": continue
                    stamp=pd.to_datetime(out.get("Signal UTC"),utc=True,errors="coerce")
                    if pd.isna(stamp) or int(stamp.timestamp())!=t: continue
                    if variant:
                        if biases is None: biases={k:structure_bias(v) for k,v in closed.items()}
                        if variant not in confirmations(window,side,alignment(timeframe,out["Direction"],biases)=="HTF aligned"): continue
                    candidate=dict(pair="BTCUSD",timeframe=timeframe,strategy=sid,version="2.2",mode="Local backtest",side=out["Direction"],signal_close=t+step,reference_entry=float(out["Reference entry"]),stop=float(out["Stop"]),tp2_price=float(out["TP2"]),filled=False,tp1=False,tp2=False,tp3=False,sl=False,status="PENDING")
                    if liquidity:
                        def close_frame(frame,seconds): return None if frame is None else frame.assign(close_time=frame.timestamp+seconds)
                        zones=[]
                        for name in ("OB zone","FVG zone"):
                            val=out.get(name)
                            if isinstance(val,(list,tuple)) and len(val)==2: zones.append(tuple(sorted(map(float,val))))
                        plan=plan_exits(close_frame(window,step),candidate["reference_entry"],side,candidate["stop"],signal_close=t+step,daily=close_frame(closed.get("1D"),FRAMES["1D"]),weekly=close_frame(closed.get("1W"),FRAMES["1W"]),zones=zones)
                        if not plan["accepted"]: continue
                        candidate.update(version="liquidity-v1",reference_entry=plan["entry"],stop=plan["stop"],atr=plan["atr"],target_pools=plan["targets"])
                        for k,target in enumerate(plan["targets"],1): candidate[f"tp{k}_price"]=target["price"]
                    state["active"]=candidate; break
            if (i-first_index+1)%100==0:
                checkpoint()
                if progress: progress(resolved,limit)
        batch=state["trades"][initial:]; state.pop("pending_batch",None)
        state["batches"].append(dict(resolved=resolved,first=initial,last=len(state["trades"]),cursor=state["cursor"]))
        conn.execute("INSERT OR REPLACE INTO state VALUES (?,?)",(key,json.dumps(state,allow_nan=False)))
    return dict(strategy=sid,batch=batch,cumulative=state["trades"],active=state["active"],resolved=resolved,exhausted=state["cursor"]>=end-step,target_reached=completed+resolved>=500)
