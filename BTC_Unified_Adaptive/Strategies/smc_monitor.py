"""Paper research only. JSON outcome store, next-open execution, fixed 2R."""
import argparse, json, hashlib, os, time
from pathlib import Path
import pandas as pd
from btc_reversal import MODELS, detect, candles
from smc_strategy_registry import strategy_id
from adaptive_smc_rsi import confirmations
from liquidity_exits import plan_exits
from btc_reversal import structure_bias, alignment, cost_target

FRAMES={"1M":60,"5M":300,"15M":900,"30M":1800,"1H":3600,"4H":14400,"6H":21600,"12H":43200,"1D":86400,"1W":604800}
ASSETS=("BTC","ETH","SOL","ZEC")
def load(asset):
    p=Path("data")/f"{asset.lower()}_setup_outcomes.json"
    return p,json.loads(p.read_text()) if p.exists() else []
def save(p,rows):
    p.parent.mkdir(exist_ok=True)
    tmp=p.with_suffix(".tmp"); tmp.write_text(json.dumps(rows,indent=2,allow_nan=False)); os.replace(tmp,p)
def advance(row,bar,step,*,minute_owned=False):
    t=int(bar.timestamp)
    if row["status"]!="PENDING" or t<row["signal_close"] or t<=row.get("last_bar",-1): return
    # Filled forward trades are owned by minute reconciliation, not coarse bars.
    if minute_owned and row.get("mode")=="Forward paper" and row.get("filled"):
        return
    if t!=row.get("last_bar",row["signal_close"]-step)+step:
        if row.get("filled"):
            row["coverage_gap"]=True
        else:
            row["status"]="GAP"
        return
    row.pop("coverage_gap",None)
    row["last_bar"]=t
    sign=1 if row["side"]=="Long" else -1
    if not row["filled"]:
        e=float(bar.open)*(1+sign*.0005); s=row["stop"]
        if sign*(e-s)<=0: row["status"]="EXPIRED"; return
        adjusted=cost_target(e,s,sign) if row.get("version") in ("2.1","2.2") else None
        if row.get("version") in ("2.1","2.2") and adjusted is None:
            row.update(status="EXPIRED",exit_reason="INVALID_COST_TARGET"); return
        if row.get("version")=="liquidity-v1":
            target=row["tp2_price"]*(1-sign*.0005)
            stop_fill=s*(1-sign*.0005)
            risk=sign*(e-stop_fill)+.001*(e+stop_fill)
            if risk<=0 or sign*(target-e)-.001*(e+target)<2*risk or sign*(row["tp1_price"]-e)<=0:
                row.update(status="EXPIRED",exit_reason="STRUCTURAL_RR_AT_FILL"); return
        row.update(filled=True,entry=e,filled_at=t,risk=abs(e-s))
        if minute_owned and row.get("mode")=="Forward paper": row["minute_checked_until"]=t
        if str(row.get('pair','')).endswith('USDTUSD') or str(row.get('pair','')).endswith('USDT'):
            row.update(position_notional=10.0,qty=10.0/e)
        if row.get("version")!="liquidity-v1":
            for k in (1,2,3): row[f"tp{k}_price"]=e+sign*k*row["risk"]
        if adjusted is not None: row["tp2_price"]=adjusted
    if minute_owned and row.get("mode")=="Forward paper": return
    e,s,r=row["entry"],row["stop"],row["risk"]
    adverse=float(bar.low if sign==1 else bar.high); favorable=float(bar.high if sign==1 else bar.low)
    stop=sign*(adverse-s)<=0; target=sign*(favorable-row["tp2_price"])>=0
    if stop or target:
        exit_price=(min(s,float(bar.open)) if sign==1 else max(s,float(bar.open))) if stop else row["tp2_price"]
        exit_price*=1-sign*.0005
        row.update(exit_price=exit_price,exit_reason="SL" if stop else "TP2",sl=bool(stop),tp2=bool(target and not stop),status="SL" if stop else "TP2",resolved_at=t+step,net_r=(sign*(exit_price-e)-.001*(e+exit_price))/r, same_bar_conflict=bool(stop and target))
        row["sl_at" if stop else "tp2_at"]=t+step
    elif t>=row["signal_close"]+79*step:
        x=float(bar.close)*(1-sign*.0005)
        row.update(exit_price=x,exit_reason="TIME_EXPIRY",status="EXPIRED",resolved_at=t+step,net_r=(sign*(x-e)-.001*(e+x))/r)
    if not stop:
        for k in (1,2):
            if sign*(favorable-row[f"tp{k}_price"])>=0: row[f"tp{k}"]=True
def validate_active_ledger(rows, asset, tf, mode):
    """Fail closed before scanning on duplicate IDs or concurrent pending setups."""
    ids=[row.get("setup_id") for row in rows]
    if len(ids)!=len(set(ids)):
        raise ValueError(f"{asset} {tf}: duplicate setup_id in existing ledger")
    active={}
    for row in rows:
        if row.get("timeframe")!=tf or row.get("mode")!=mode or row.get("status")!="PENDING":
            continue
        strategy=str(row.get("strategy","" )).split(" ",1)[0]
        if not strategy:
            raise ValueError(f"{asset} {tf}: pending row has no strategy identity")
        active.setdefault(strategy,[]).append(row)
    conflicts={key:items for key,items in active.items() if len(items)>1}
    if conflicts:
        detail=", ".join(f"{key}={len(items)}" for key,items in sorted(conflicts.items()))
        raise ValueError(f"{asset} {tf}: multiple pending setups for one strategy: {detail}")


def validate_scan_coverage(d, step, last=None, *, now=None):
    """Reject incomplete scan windows before mutating trades or checkpoints."""
    stamps=[int(t) for t in d.timestamp]
    if len(stamps)<100:
        raise ValueError("Insufficient candle warmup")
    if any(b-a!=step for a,b in zip(stamps,stamps[1:])):
        raise ValueError("Missing or duplicate candles in scan window")
    if now is not None and stamps[-1]+step>now:
        raise ValueError("Developing candle in scan window")
    if last is not None:
        pending=[i for i,t in enumerate(stamps) if t>last]
        if pending and (stamps[pending[0]]!=last+step or pending[0]<99):
            raise ValueError("Missing checkpoint continuity or warmup")
        if stamps[-1]<last:
            raise ValueError("Market data older than checkpoint")
    return stamps

def scan(d,asset,tf,rows,mode,replay=False,contexts=None,checkpoint=None):
    validate_active_ledger(rows,asset,tf,mode)
    from strategy_configuration import load as load_config, allowed
    config=load_config()
    step=FRAMES[tf]; seen={r["setup_id"] for r in rows}
    active=[r for r in rows if r["timeframe"]==tf and r["mode"]==mode and r["status"]=="PENDING"]
    cursor_key=f"{asset}:{tf}"
    if checkpoint is not None:
        if replay: raise ValueError("Checkpoint mode requires forward scan")
        last=int(checkpoint)
        recovering=False
    else:
        cursor_key=f"{asset}:{tf}"
        cursor_path=Path("data/altcoin_smc_scan_cursors.json" if asset.endswith("USDT") else "data/smc_scan_cursors.json")
        if not cursor_path.exists() and asset.endswith("USDT") and Path("data/smc_scan_cursors.json").exists():
            legacy=json.loads(Path("data/smc_scan_cursors.json").read_text())
            cursor_path.write_text(json.dumps({k:v for k,v in legacy.items() if k.split(":")[0].endswith("USDT")}))
        cursors=json.loads(cursor_path.read_text()) if cursor_path.exists() else {}
        last=cursors.get(cursor_key)
        recovery_key=cursor_key+":recovery_v1"
        recovering=not replay and tf in ("15M","30M","1H","4H") and not cursors.get(recovery_key)
    existing={(x["strategy"],x["side"],x["signal_close"]) for x in rows if x["timeframe"]==tf and x["mode"]==mode}
    experiment_start=int(pd.Timestamp("2026-12-06T04:26:00Z").timestamp())
    # Bootstrap/recovery uses an experiment boundary, not a persisted candle cursor.
    persisted_last=None if recovering or replay else last
    validate_scan_coverage(d,step,persisted_last,now=None if replay else int(time.time()))
    if recovering: last=experiment_start-step-1
    if not replay and last is None: last=experiment_start-step-1
    indices=range(99,len(d)) if replay else [i for i in range(99,len(d)) if int(d.timestamp.iloc[i])>(last if last is not None else int(d.timestamp.iloc[-1])-step)]
    if not replay and last is not None and int(d.timestamp.iloc[99])>last+step:
        print(f"Coverage gap: {cursor_key}; missing warmup or candles")
    for i in indices:
        bar=d.iloc[i]
        for row in active:
            advance(row,bar,step,minute_owned=not replay and checkpoint is None and mode=="Forward paper")
        if not replay and mode=="Forward paper" and checkpoint is None:
            minute=(contexts or {}).get("1M")
            if minute is None:
                raise ValueError("Missing minute exit context")
            reconcile_filled(active,asset,minute,closed_before=int(bar.timestamp)+step)
            if any(r.get("coverage_gap") for r in active if r.get("filled") and r.get("status")=="PENDING"):
                raise ValueError("Unverified minute coverage; entry scan halted")
        active=[r for r in active if r["status"]=="PENDING"]
        window=d.iloc[max(0,i-499):i+1].reset_index(drop=True)
        adaptive_start=int(pd.Timestamp('2026-12-06T19:45:00Z').timestamp())
        stamp=int(bar.timestamp)+step
        biases={k:structure_bias(v[v.timestamp+FRAMES[k]<=stamp]) for k,v in (contexts or {}).items() if FRAMES[k]>step}
        filters={s:confirmations(window,s,alignment(tf,d,biases)=='HTF aligned') for s,d in ((1,'Long'),(-1,'Short'))} if not replay and adaptive_start<=stamp<adaptive_start+15*86400 else {}
        higher=sorted((FRAMES[k],k) for k in (contexts or {}) if FRAMES[k]>step)
        htf=None
        if higher:
            seconds,key=higher[0]
            frame=contexts[key]
            htf=frame[frame.timestamp+seconds<=stamp]
        for model in MODELS:
            for side in (1,-1):
                if not allowed(asset,strategy_id(model),tf,side,config): continue
                out=detect(window,side,model,htf)
                if "Reference entry" not in out: continue
                signal=pd.to_datetime(out.get("Signal UTC"),utc=True,errors="coerce")
                if pd.isna(signal) or int(signal.timestamp())!=int(bar.timestamp): continue
                stamp=int(bar.timestamp)+step
                sid=strategy_id(model); direction=out["Direction"]
                if filters and filters.get(side):
                    def closed_frame(frame,seconds):
                        return None if frame is None else frame.assign(close_time=frame.timestamp+seconds)
                    zones=[]
                    for z in ("OB zone","FVG zone"):
                        val=out.get(z)
                        if isinstance(val,(list,tuple)) and len(val)==2:
                            zones.append(tuple(sorted(map(float,val))))
                    plan=plan_exits(closed_frame(window,step),float(out["Reference entry"]),side,float(out["Stop"]),signal_close=stamp,daily=closed_frame((contexts or {}).get("1D"),86400),weekly=closed_frame((contexts or {}).get("1W"),604800),zones=zones)
                    if plan["accepted"]:
                        for variant in filters[side]:
                            lid=sid+":"+variant+":LIQ"
                            if any(str(x.get("strategy","")).split(" ",1)[0]==lid for x in active): continue
                            name=lid+" "+model
                            key_l=hashlib.sha256(f"{asset}:{tf}:{lid}:{direction}:{stamp}:{mode}".encode()).hexdigest()
                            if key_l in seen or (name,direction,stamp) in existing: continue
                            lr=dict(setup_id=key_l,pair=asset+"USD",timeframe=tf,strategy=name,version="liquidity-v1",experiment="adaptive-liquidity",htf_alignment=alignment(tf,direction,biases),htf_biases=biases,side=direction,mode=mode,signal_close=stamp,reference_entry=plan["entry"],stop=plan["stop"],atr=plan["atr"],target_pools=plan["targets"],filled=False,tp1=False,tp2=False,tp3=False,sl=False,status="PENDING")
                            for k,t in enumerate(plan["targets"],1): lr[f"tp{k}_price"]=t["price"]
                            rows.append(lr); active.append(lr); seen.add(key_l); existing.add((name,direction,stamp))
                for variant in filters.get(side,()):
                    aid=sid+":"+variant
                    if any(str(x.get("strategy","")).split(" ",1)[0]==aid for x in active): continue
                    name=aid+" "+model
                    akey=hashlib.sha256(f"{asset}:{tf}:{aid}:2.2:{direction}:{stamp}:{mode}".encode()).hexdigest()
                    identity_a=(name,direction,stamp)
                    if akey in seen or identity_a in existing: continue
                    row_a=dict(setup_id=akey,pair=asset+"USD",timeframe=tf,strategy=name,version="2.2",experiment="adaptive-15d",htf_alignment=alignment(tf,direction,biases),htf_biases=biases,side=direction,mode=mode,signal_close=stamp,reference_entry=float(out["Reference entry"]),stop=float(out["Stop"]),tp2_price=float(out["TP2"]),filled=False,tp1=False,tp2=False,tp3=False,sl=False,status="PENDING")
                    rows.append(row_a); active.append(row_a); seen.add(akey); existing.add(identity_a)
                if not replay and any(str(x.get("strategy","")).split(" ",1)[0]==sid for x in active): continue
                version="2.0" if replay else "2.2"
                biases={k:structure_bias(v[v.timestamp+FRAMES[k]<=stamp]) for k,v in (contexts or {}).items() if FRAMES[k]>step}
                classification=alignment(tf,direction,biases)
                key=hashlib.sha256(f"{asset}:{tf}:{sid}:{version}:{direction}:{stamp}:{mode}".encode()).hexdigest()
                identity=(sid+" "+model,direction,stamp)
                if key in seen or identity in existing or (not replay and stamp<experiment_start): continue
                row=dict(setup_id=key,pair=asset+"USD",timeframe=tf,strategy=sid+" "+model,version=version,recovered=bool(recovering),htf_alignment=classification,htf_biases=biases,side=direction,mode=mode,signal_close=stamp,reference_entry=float(out["Reference entry"]),stop=float(out["Stop"]),tp2_price=float(out["TP2"]),filled=False,tp1=False,tp2=False,tp3=False,sl=False,status="PENDING")
                rows.append(row); active.append(row); seen.add(key); existing.add(identity)
    if checkpoint is None and not replay and len(indices):
        if recovering: cursors[recovery_key]=True
        cursors[cursor_key]=int(d.timestamp.iloc[-1])
        print(f"{cursor_key}: scanned {len(indices)} candles; recovered={recovering}; stored={sum(x['timeframe']==tf and x['mode']==mode for x in rows)}")
        cursor_path.parent.mkdir(exist_ok=True)
        cursor_path.write_text(json.dumps(cursors,indent=2))
def recover_minutes(asset,start,minute_data):
    import requests,time
    # Recover internal gaps as well as missing history, with bounded work.
    data=minute_data.sort_values("timestamp").drop_duplicates("timestamp")
    end=int(data.timestamp.iloc[-1])+60 if not data.empty else int(time.time())//60*60
    stop=min(end,start+10000*60)
    known=set(int(t) for t in data.timestamp)
    chunks=[]
    cursor=start
    requests_used=0
    while cursor<stop and requests_used<10:
        if cursor in known:
            cursor+=60
            continue
        boundary=min(stop,cursor+1000*60)
        try:
            r=requests.get(f"https://www.bitstamp.net/api/v2/ohlc/{asset.lower()}usd/",params={"step":60,"limit":1000,"start":cursor,"end":boundary-1,"exclude_current_candle":"true"},timeout=12)
            requests_used+=1
            r.raise_for_status()
            d=pd.DataFrame(r.json()["data"]["ohlc"])
            if d.empty: break
            for col in ("timestamp","open","high","low","close"): d[col]=pd.to_numeric(d[col])
            d=d[(d.timestamp>=cursor)&(d.timestamp<boundary)]
            if d.empty: break
            chunks.append(d)
            known.update(int(t) for t in d.timestamp)
            if cursor not in known: break
        except Exception as exc:
            print(f"{asset} minute recovery paused at {cursor}: {type(exc).__name__}",flush=True)
            break
    return pd.concat([data,*chunks],ignore_index=True).drop_duplicates("timestamp").sort_values("timestamp") if chunks else data


def minute_exit_start(row):
    # Explicit minute cursors are authoritative, including the fill candle.
    fill=int(row["filled_at"])
    if row.get("minute_checked_until") is not None:
        return max(fill,int(row["minute_checked_until"]))
    # Legacy 1M rows already processed their last_bar via advance().
    if row.get("timeframe")=="1M" and row.get("last_bar")==fill:
        return fill+60
    # Higher-timeframe legacy rows require minute replay from fill.
    return fill

def reconcile_filled(rows, asset, minute_data, *, closed_before=None):
    # Reconcile only already-filled forward trades using the same exchange.
    # Do not invent fills or infer ordering inside a candle.
    starts=[minute_exit_start(r) for r in rows if r.get("mode")=="Forward paper" and r.get("status")=="PENDING" and r.get("filled")]
    if starts:
        try: minute_data=recover_minutes(asset,min(starts),minute_data)
        except Exception as e: print(f"{asset} minute recovery failed: {e}",flush=True)
    cutoff=int(time.time()) if closed_before is None else min(int(time.time()),int(closed_before))
    minute_data=minute_data[minute_data.timestamp+60<=cutoff].sort_values("timestamp").drop_duplicates("timestamp")
    for row in rows:
        if row.get("mode")!="Forward paper" or row.get("status")!="PENDING" or not row.get("filled"):
            continue
        step=FRAMES[row["timeframe"]]
        start=minute_exit_start(row)
        bars=minute_data[minute_data.timestamp>=start]
        expected=start
        for bar in bars.itertuples():
            t=int(bar.timestamp)
            if t!=expected:
                row["coverage_gap"]=True
                break
            sign=1 if row["side"]=="Long" else -1
            e,s,r=row["entry"],row["stop"],row["risk"]
            adverse=bar.low if sign==1 else bar.high
            favorable=bar.high if sign==1 else bar.low
            stop=sign*(adverse-s)<=0
            target=sign*(favorable-row["tp2_price"])>=0
            row["minute_checked_until"]=t+60
            row.pop("coverage_gap",None)
            if stop or target:
                x=(min(s,bar.open) if sign==1 else max(s,bar.open)) if stop else row["tp2_price"]
                x*=1-sign*.0005
                status="SL" if stop else "TP2"
                row.update(status=status,exit_reason=status,exit_price=x,sl=bool(stop),tp2=bool(target and not stop),resolved_at=t+60,net_r=(sign*(x-e)-.001*(e+x))/r,same_bar_conflict=bool(stop and target),execution_source="Bitstamp closed 1m reconciliation")
                row["sl_at" if stop else "tp2_at"]=t+60
                break
            if t+60>=int(row["signal_close"])+80*step:
                x=float(bar.close)*(1-sign*.0005)
                row.update(status="EXPIRED",exit_reason="TIME_EXPIRY",exit_price=x,resolved_at=t+60,net_r=(sign*(x-e)-.001*(e+x))/r,execution_source="Bitstamp closed 1m reconciliation")
                break
            expected=t+60
        if row.get("status")=="PENDING" and expected+60<=cutoff:
            row["coverage_gap"]=True
        if row.get("status")=="PENDING" and expected>start:
            # Advance the higher-timeframe cursor only through fully verified bars.
            complete=int(row["filled_at"])+((expected-int(row["filled_at"]))//step-1)*step
            row["last_bar"]=max(int(row.get("last_bar",complete)),complete)


def reconcile_gap_rows(rows, asset, minute_data, *, closed_before=None):
    """Replay GAP trades from verified closed Bitstamp 1m candles.

    Only 1M legacy gaps are currently present. Preserve GAP when the source
    cannot provide a contiguous sequence; never guess an exit or fill.
    """
    gaps=[r for r in rows if r.get("mode")=="Forward paper"
          and r.get("status")=="GAP" and r.get("timeframe")=="1M"]
    unsupported=[r for r in rows if r.get("mode")=="Forward paper"
                 and r.get("status")=="GAP" and r.get("timeframe")!="1M"]
    if unsupported:
        raise ValueError(f"{asset}: non-1M GAP rows require timeframe-native recovery")
    if not gaps:
        return {"replayed":0,"still_gapped":0,"resolved":0}
    starts=[]
    for row in gaps:
        if row.get("filled"):
            anchor=row.get("last_bar",row.get("filled_at",row["signal_close"]-60))
        else:
            anchor=row.get("last_bar",int(row["signal_close"])-60)
        starts.append(int(anchor)+60)
    recovered=recover_minutes(asset,min(starts),minute_data)
    recovered=recovered.sort_values("timestamp").drop_duplicates("timestamp")
    recovered=recovered[recovered.timestamp+60<=int(time.time())]
    if closed_before is not None:
        recovered=recovered[recovered.timestamp+60<=closed_before]
    replayed=resolved=still_gapped=0
    for row in gaps:
        if row.get("filled"):
            anchor=row.get("last_bar",row.get("filled_at",int(row["signal_close"])-60))
        else:
            anchor=row.get("last_bar",int(row["signal_close"])-60)
        expected=int(anchor)+60
        bars=recovered[recovered.timestamp>=expected]
        if bars.empty or int(bars.timestamp.iloc[0])!=expected:
            row["coverage_gap"]=True
            still_gapped+=1
            continue
        # Work on a copy; only publish the replayed state after validating bars.
        candidate=dict(row)
        candidate["status"]="PENDING"
        candidate.pop("coverage_gap",None)
        for bar in bars.itertuples():
            stamp=int(bar.timestamp)
            if stamp!=expected:
                candidate["status"]="GAP"
                candidate["coverage_gap"]=True
                break
            advance(candidate,bar,60)
            replayed+=1
            expected+=60
            if candidate["status"]!="PENDING":
                break
        if candidate["status"]=="GAP":
            candidate["coverage_gap"]=True
            still_gapped+=1
        else:
            candidate.pop("coverage_gap",None)
            if candidate["status"]!="PENDING":
                resolved+=1
        row.clear()
        row.update(candidate)
    return {"replayed":replayed,"still_gapped":still_gapped,"resolved":resolved}

def main():
    p=argparse.ArgumentParser(); p.add_argument("--asset",choices=ASSETS); p.add_argument("--tf",choices=FRAMES); p.add_argument("--csv"); args=p.parse_args()
    if args.csv:
        if not args.asset or not args.tf: p.error("CSV requires asset and tf")
        d=pd.read_csv(args.csv).sort_values("timestamp").reset_index(drop=True)
        if len(d)<100 or not d.timestamp.diff().dropna().eq(FRAMES[args.tf]).all(): raise ValueError("Insufficient or gapped history")
        path,rows=load(args.asset)
        rows=[r for r in rows if not (r["mode"]=="Historical replay" and r["timeframe"]==args.tf)]
        scan(d,args.asset,args.tf,rows,"Historical replay",True); save(path,rows)
    else:
        errors=[]
        for asset in ([args.asset] if args.asset else ASSETS):
            path,rows=load(asset)
            contexts={}
            for tf,step in FRAMES.items():
                if asset == 'ZEC' and tf == '1W':
                    continue
                try: contexts[tf]=candles(step,asset)
                except Exception as e: errors.append(f"{asset} {tf}: {e}")
                save(path,rows)
            if "1M" in contexts:
                gap_result=reconcile_gap_rows(rows,asset,contexts["1M"])
                print(f"{asset} GAP reconciliation: {gap_result}",flush=True)
            for tf in ([args.tf] if args.tf else FRAMES):
                if asset == 'ZEC' and tf == '1W':
                    continue
                if tf not in contexts:
                    print(f"Skipping {asset} {tf}: validated candles unavailable; cursor and trades retained")
                    continue
                # No cross-asset peer download: each asset is scanned independently.
                try: scan(contexts[tf],asset,tf,rows,"Forward paper",contexts=contexts)
                except Exception as e: errors.append(f"{asset} {tf}: {e}")
            if "1M" in contexts:
                gap_result=reconcile_gap_rows(rows,asset,contexts["1M"])
                print(f"{asset} post-scan GAP reconciliation: {gap_result}",flush=True)
                reconcile_filled(rows,asset,contexts["1M"])
            save(path,rows)
        if errors: print("\n".join(errors)); raise SystemExit(1)
if __name__=="__main__": main()
