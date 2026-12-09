"""Local BTC 1M baseline runner; no production ledger writes."""
import json
from local_trade_rca import observe, diagnose, post_stop
import sqlite3
from pathlib import Path
from smc_monitor import advance, MODELS, detect, strategy_id as base_strategy_id
import inspect
_DETECT_PARAMS = inspect.signature(detect).parameters

def compatible_detect(window, side, model, htf, peer):
    args = (window, side, model, htf)
    if "peer" in _DETECT_PARAMS:
        return detect(*args, peer=peer)
    if "peer_closed" in _DETECT_PARAMS:
        return detect(*args, peer_closed=peer)
    if any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in _DETECT_PARAMS.values()) or sum(p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD) for p in _DETECT_PARAMS.values()) >= 5:
        return detect(*args, peer)
    if peer is not None:
        raise ValueError("Selected strategy engine does not support peer data; update the local strategy engine.")
    return detect(*args)

from local_price_action import MODELS as PA_MODELS, detect_price_action

def strategy_id(model):
    return model if model in PA_MODELS else base_strategy_id(model)
import pandas as pd
from backtesting_lab.context import build_context, closed_context
from adaptive_smc_rsi import VARIANTS, confirmations
from btc_reversal import structure_bias, alignment
from liquidity_exits import plan_exits
from smc_monitor import FRAMES

DEFAULT_RESULTS = Path.home() / "CryptoBacktesting" / "btc_results.sqlite3"

def run_batch(data, model, *, start, end, limit=50, variant=None, liquidity=False, db=DEFAULT_RESULTS, progress=None, prepared_context=None, peer=None, signal_cache=None, timeframe='1M', confirmation_frames=(), scan_progress=None, cancel_event=None, direction="Both", max_trades=250, use_volume=True):
    """Run one base model, preserving state between nonoverlapping batches."""
    if (liquidity and variant is None) or variant not in (None,*VARIANTS) or (model not in MODELS and model not in PA_MODELS) or not isinstance(max_trades,int) or not 1<=max_trades<=10000 or not 1<=limit<=max_trades or start>=end:
        raise ValueError("Invalid batch settings")
    if direction not in ("Both","BUY","SELL"): raise ValueError("Unsupported direction")
    if timeframe not in FRAMES: raise ValueError("Unsupported timeframe")
    if model in PA_MODELS and (variant or liquidity or confirmation_frames):
        raise ValueError("Phase One PA requires standalone execution without additional filters")
    step=FRAMES[timeframe]
    confirmation_frames=tuple(sorted(set(confirmation_frames),key=lambda k: FRAMES.get(k,0)))
    if any(k not in FRAMES or FRAMES[k]<=step for k in confirmation_frames):
        raise ValueError('Confirmation frames must be higher than entry timeframe')
    offset=345600 if timeframe=="1W" else 0
    start=((start-offset+step-1)//step)*step+offset
    end=((end-offset)//step)*step+offset
    if start>=end: raise ValueError("No complete execution candles in date range")
    d=data.sort_values("timestamp").reset_index(drop=True)
    if d.empty or not (d.timestamp.diff().dropna()==60).all():
        raise ValueError("Incomplete minute coverage")
    if int(d.timestamp.iloc[0])>start-99*step or int(d.timestamp.iloc[-1])<end-60:
        raise ValueError("Missing warmup or requested history")
    if strategy_id(model)=="DOW09":
        if peer is None: raise ValueError("DOW09 requires ETH minute confirmation history")
        peer=peer.sort_values("timestamp").reset_index(drop=True)
        if peer.empty or not (peer.timestamp.diff().dropna()==60).all() or int(peer.timestamp.iloc[0])>start-499*step or int(peer.timestamp.iloc[-1])<end-60:
            raise ValueError("Incomplete ETH confirmation history")
    db=Path(db); db.parent.mkdir(parents=True,exist_ok=True)
    minute_data=d
    context=build_context(d) if prepared_context is None else prepared_context
    if step>60:
        d=context[timeframe].reset_index(drop=True)
        if peer is not None: peer=build_context(peer)[timeframe]
    if variant or liquidity:
        initial_context=closed_context(context,start)
        if any(len(frame)<20 for frame in initial_context.values()):
            raise ValueError("Insufficient higher-timeframe warmup: require 20 complete candles per timeframe")
    if confirmation_frames and any(len(closed_context(context,start)[k])<20 for k in confirmation_frames):
        raise ValueError('Insufficient closed confirmation history')
    sid=strategy_id(model)+(":"+variant if variant else "")+(":LIQ" if liquidity else "")
    if model in PA_MODELS: sid += ":SCENARIO6:VOL" if use_volume else ":SCENARIO6:NO_VOL"
    suffix="warm-v5:"+",".join(confirmation_frames) if confirmation_frames else "warm-v4"
    key=f"BTC:{timeframe}:{sid}:{start}:{end}:{suffix}:{direction}"+(f":target={max_trades}" if max_trades!=250 else "")
    with sqlite3.connect(db,timeout=30) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS state (scope TEXT PRIMARY KEY, payload TEXT NOT NULL)")
        saved=conn.execute("SELECT payload FROM state WHERE scope=?",(key,)).fetchone()
        expected_payload=saved[0] if saved else None
        state=json.loads(saved[0]) if saved else dict(cursor=start-step,active=None,trades=[],batches=[])
        completed=sum(row["status"] in ("SL","TP2") for row in state["trades"])
        remaining=max(0,max_trades-completed)
        if not state.get("pending_batch") and (remaining==0 or state["cursor"]>=end-step):
            return dict(strategy=sid,batch=[],cumulative=state["trades"],active=state["active"],resolved=0,exhausted=state["cursor"]>=end-step,target_reached=remaining==0)
        limit=min(limit,remaining)
        pending=state.get("pending_batch")
        if pending:
            initial=pending["first"]
            limit=pending["limit"]
        else:
            initial=len(state["trades"])
            state["pending_batch"]=dict(first=initial,limit=limit)
        resolved=sum(row["status"] in ("SL","TP2") for row in state["trades"][initial:])
        completed-=resolved
        def checkpoint():
            nonlocal expected_payload
            payload=json.dumps(state,allow_nan=False)
            conn.execute("BEGIN IMMEDIATE")
            current=conn.execute("SELECT payload FROM state WHERE scope=?",(key,)).fetchone()
            if (current[0] if current else None)!=expected_payload:
                conn.rollback()
                raise RuntimeError("Checkpoint changed concurrently; retry execution.")
            conn.execute("INSERT OR REPLACE INTO state VALUES (?,?)",(key,payload))
            conn.commit()
            expected_payload=payload

        first_index=int(d.timestamp.searchsorted(max(start,state['cursor']+step)))
        cancelled=False
        for i,bar in enumerate(d.iloc[first_index:].itertuples(index=False),start=first_index):
            if cancel_event is not None and cancel_event.is_set():
                checkpoint()
                cancelled=True
                break
            if resolved>=limit: break
            t=int(bar.timestamp)
            if t<=state["cursor"] or t<start: continue
            if t>=end: break
            if model in PA_MODELS:
                for past in state["trades"][-21:]:
                    post_stop(past,bar,step)
            closed_trade=False
            row=state["active"]
            if row:
                advance(row,bar,step)
                if model in PA_MODELS:
                    observe(row,bar)
                    diagnose(row)
                if row["status"]!="PENDING":
                    state["trades"].append(row)
                    closed_trade=True
                    resolved+=row["status"] in ("SL","TP2")
                    state["active"]=None
            state["cursor"]=t
            if resolved>=limit:
                checkpoint()
                if progress: progress(resolved,limit)
                if scan_progress: scan_progress(t,resolved,limit)
                break
            if state["active"] is None and not closed_trade and i>=99:
                window=d.iloc[max(0,i-499):i+1].reset_index(drop=True)
                needs_context = model not in PA_MODELS or bool(confirmation_frames) or bool(variant) or liquidity
                closed=closed_context(context,t+step) if needs_context else {}
                higher=[k for k in FRAMES if FRAMES[k]>step]
                htf=closed.get(higher[0]) if higher else None
                peer_closed=None if peer is None else peer.iloc[:peer.timestamp.searchsorted(t+step-step,side='right')].tail(500)
                biases=None
                candidates=[]
                for side in ((1,) if direction=="BUY" else (-1,) if direction=="SELL" else (1,-1)):
                    cache_key=(timeframe,model,t,side,use_volume)
                    if signal_cache is not None and cache_key in signal_cache:
                        out=signal_cache[cache_key]
                    else:
                        out=detect_price_action(window,side,model,use_volume=use_volume) if model in PA_MODELS else compatible_detect(window,side,model,htf,peer_closed)
                        if signal_cache is not None:
                            signal_cache[cache_key]=out
                    if "Reference entry" not in out: continue
                    setup_id = f"{model}:{side}:{out.get('Setup timestamp')}" if model in PA_MODELS and out.get("Setup timestamp") is not None else None
                    if setup_id and setup_id in state.get("seen_setups",[]): continue
                    if confirmation_frames:
                        if biases is None: biases={k:structure_bias(v) for k,v in closed.items()}
                        if alignment(timeframe,out["Direction"],{k:biases[k] for k in confirmation_frames})!="HTF aligned": continue
                    stamp=pd.to_datetime(out.get("Signal UTC"),utc=True,errors="coerce")
                    if pd.isna(stamp) or int(stamp.timestamp())!=t: continue
                    if variant:
                        if biases is None: biases={k:structure_bias(v) for k,v in closed.items()}
                        if variant not in confirmations(window,side,alignment(timeframe,out["Direction"],biases)=="HTF aligned"): continue
                    candidate=dict(pair="BTCUSD",timeframe=timeframe,strategy=sid,version="2.2",mode="Local backtest",side=out["Direction"],signal_close=t+step,reference_entry=float(out["Reference entry"]),stop=float(out["Stop"]),tp2_price=float(out["TP2"]),filled=False,tp1=False,tp2=False,tp3=False,sl=False,status="PENDING")
                    candidate["entry_reason"] = str(out.get("Reason") or out.get("Entry reason") or out.get("Evidence") or (": ".join(PA_MODELS[model]) if model in PA_MODELS else f"{model}: detector returned a valid entry"))
                    candidate["signal_evidence"] = json.dumps(out, default=str)
                    candidate["entry_filters"] = json.dumps({"variant":variant,"htf":list(confirmation_frames),"liquidity":liquidity})
                    candidate["signal_utc"] = str(stamp)
                    candidate["trade_direction"] = "BUY" if side == 1 else "SELL"
                    if liquidity:
                        def close_frame(frame,step):
                            return None if frame is None else frame.assign(close_time=frame.timestamp+step)
                        zones=[]
                        for name in ("OB zone","FVG zone"):
                            val=out.get(name)
                            if isinstance(val,(list,tuple)) and len(val)==2:
                                zones.append(tuple(sorted(map(float,val))))
                        plan=plan_exits(close_frame(window,step),candidate["reference_entry"],side,candidate["stop"],signal_close=t+step,daily=close_frame(closed.get("1D"),FRAMES["1D"]),weekly=close_frame(closed.get("1W"),FRAMES["1W"]),zones=zones)
                        if not plan["accepted"]: continue
                        candidate.update(version="liquidity-v1",reference_entry=plan["entry"],stop=plan["stop"],atr=plan["atr"],target_pools=plan["targets"])
                        for k,target in enumerate(plan["targets"],1):
                            candidate[f"tp{k}_price"]=target["price"]
                    if setup_id:
                        candidate["setup_id"]=setup_id
                        candidate["entry_method"]=out.get("Entry method")
                        candidate["rvol"]=out.get("RVOL")
                        candidate["volume_filter"]=use_volume
                        closes=window.close
                        change=float(closes.iloc[-1]-closes.iloc[-21])
                        noise=float(closes.diff().abs().iloc[-20:].sum())
                        efficiency=change/noise if noise>0 else 0.0
                        candidate["market_regime"]="UP" if efficiency>=.25 else "DOWN" if efficiency<=-.25 else "SIDEWAYS"
                        # V6: classify each confirmed pattern in its market context.
                        name=PA_MODELS[model][0]
                        regime=candidate["market_regime"]
                        aligned=regime==("UP" if side==1 else "DOWN")
                        method=candidate["entry_method"]
                        continuation=any(x in name for x in ("Flag Continuation","Pennant"))
                        breakout=any(x in name for x in ("Breakout","Breakdown","Triangle","Compression","Flip","Rectangle"))
                        confirmed=method in ("Breakout","Retest")
                        if continuation:
                            scenario="Continuation"
                            allowed=aligned
                        elif breakout:
                            scenario="Breakout retest" if method=="Retest" else "Breakout"
                            allowed=aligned or confirmed
                        elif regime=="SIDEWAYS":
                            scenario="Range rejection"
                            allowed=confirmed
                        elif aligned:
                            scenario="Trend-aligned pattern"
                            allowed=True
                        else:
                            scenario="Countertrend reversal"
                            allowed=confirmed
                        candidate["market_scenario"]=scenario
                        candidate["directional_efficiency"]=float(efficiency)
                        candidate["scenario_decision"]="Accepted" if allowed else "Rejected: insufficient scenario confirmation"
                        counts=state.setdefault("scenario_counts",{})
                        count_key=scenario+":"+("accepted" if allowed else "rejected")
                        counts[count_key]=counts.get(count_key,0)+1
                        if not allowed:
                            continue
                        candidate["entry_reason"] += " | "+scenario+" | "+str(method)
                        candidates.append(candidate)
                    else:
                        state["active"]=candidate
                        break
                if model in PA_MODELS and len(candidates)==1:
                    candidate=candidates[0]
                    state.setdefault("seen_setups",[]).append(candidate["setup_id"])
                    state["active"]=candidate
                elif model in PA_MODELS and len(candidates)>1:
                    state["direction_conflicts"]=state.get("direction_conflicts",0)+1
            # Persist each processed candle, including newly opened or updated positions.
            checkpoint()
            if closed_trade or (i-first_index+1)%100==0:
                if progress: progress(resolved,limit)
                if scan_progress: scan_progress(t, resolved, limit)
        batch=state["trades"][initial:]
        if not cancelled:
            state.pop("pending_batch",None)
            state["batches"].append(dict(resolved=resolved,first=initial,last=len(state["trades"]),cursor=state["cursor"]))
        checkpoint()
    return dict(strategy=sid,batch=batch,cumulative=state["trades"],active=state["active"],resolved=resolved,exhausted=state["cursor"]>=end-step,target_reached=completed+resolved>=max_trades,cancelled=cancelled)
