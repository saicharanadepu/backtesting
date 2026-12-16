"""Closed-candle BTC reversal research; spot reference, no execution."""
import pandas as pd
import requests
import time
import math
from html import escape
from smc_strategy_registry import strategy_id, STRATEGIES
from smc_advanced import advanced
import streamlit as st

@st.cache_data(ttl=30,show_spinner=False)
def candles(step, asset='BTC'):
    if asset.endswith("USDT"):
        from altcoin_market_data import candles as alt_candles
        return alt_candles(asset,step)
    if asset not in ('BTC','ETH','SOL','ZEC'): raise ValueError('Unsupported asset')
    now=int(time.time())
    if step in (21600,43200,604800):
        base=14400 if step==43200 else 7200 if step==21600 else 86400
        # Fetch enough native candles for at least 100 complete aggregate bars.
        parts=[]
        end=now
        for _ in range(3):
            for attempt in range(3):
                try:
                    response=requests.get(f"https://www.bitstamp.net/api/v2/ohlc/{asset.lower()}usd/",params={"step":base,"limit":1000,"end":end,"exclude_current_candle":"true"},timeout=12)
                    response.raise_for_status()
                    break
                except requests.RequestException:
                    if attempt == 2: raise
                    time.sleep(2**attempt)
            part=pd.DataFrame(response.json()["data"]["ohlc"]).astype(float)
            if part.empty: break
            parts.append(part)
            end=int(part.timestamp.min())-1
            if sum(len(p) for p in parts)>=500*(step//base): break
        if not parts: raise ValueError("No native candles")
        return aggregate_closed(pd.concat(parts),base,step,now)
    r=requests.get(f"https://www.bitstamp.net/api/v2/ohlc/{asset.lower()}usd/",params={"step":step,"limit":500,"exclude_current_candle":"true"},timeout=12)
    r.raise_for_status()
    d=pd.DataFrame(r.json()["data"]["ohlc"]).astype(float).sort_values("timestamp").drop_duplicates("timestamp")
    d=d[d.timestamp+step<=now].reset_index(drop=True)
    if asset!="BTC" and not d.empty:
        # Use only the latest contiguous segment; never fabricate missing bars.
        gaps=d.index[d.timestamp.diff().ne(step)]
        if len(gaps): d=d.loc[gaps[-1]:].reset_index(drop=True)
    if len(d)<100: raise ValueError(f"Only {len(d)} contiguous closed candles; need 100")
    if not d.timestamp.diff().dropna().eq(step).all(): raise ValueError("Candle gaps detected")
    if now-d.timestamp.iloc[-1]>2*step: raise ValueError("Latest closed candle is stale")
    return d

def aggregate_closed(d,base,step,now):
    d=d.sort_values("timestamp").drop_duplicates("timestamp").copy()
    d=d[(d.timestamp+base<=now)&(d.timestamp%base==0)]
    offset=345600 if step==604800 else 0
    d["bucket"]=((d.timestamp-offset)//step)*step+offset
    g=d.groupby("bucket")
    out=g.agg(open=("open","first"),high=("high","max"),low=("low","min"),close=("close","last"),volume=("volume","sum"))
    count=g.timestamp.count()
    out=out[(count==step//base)&(out.index+step<=now)].reset_index().rename(columns={"bucket":"timestamp"})
    gaps=out.index[out.timestamp.diff().ne(step)]
    if len(gaps): out=out.loc[gaps[-1]:].reset_index(drop=True)
    if len(out)<100: raise ValueError(f"Insufficient contiguous fresh aggregate candles: {len(out)}/100 required")
    if now-out.timestamp.iloc[-1]>2*step: raise ValueError("Latest aggregate candle is stale")
    return out.tail(500).reset_index(drop=True)

MODELS=tuple(name for name,status in STRATEGIES.values() if status=='implemented')

def detect(d,side,model='Strict',htf=None):
    if model not in MODELS: raise ValueError('Unknown entry model')
    sid=strategy_id(model)
    if sid.startswith("DOW"):
        from dow_theory import detect_dow
        return detect_dow(d,side,sid,model,htf)
    if int(sid[3:])>=8: return advanced(d,side,sid,model)
    # Transform bearish prices so the same causal rules apply in both directions.
    q=d.copy()
    if side==-1:
        q["high"]=-d.low; q["low"]=-d.high; q["close"]=-d.close; q["open"]=-d.open
    h,l,c,o=q.high,q.low,q.close,q.open
    atr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1).rolling(14).mean()
    rv=q.volume/q.volume.shift().rolling(20).median()
    adaptive=rv.shift(1).rolling(60,min_periods=20).quantile(.65).clip(1.0,2.0)
    state=None; events=[]
    for i in range(25,len(q)):
        if state and (i-state["start"]>80 or l.iloc[i]<state["extreme"]):
            state=None
        if state is None:
            if model=="Continuation":
                ceiling=h.iloc[i-20:i].max()
                if c.iloc[i]>ceiling and c.iloc[i]-o.iloc[i]>.7*atr.iloc[i] and c.iloc[i]>c.iloc[i-20:i].mean() and c.iloc[i-1]>c.iloc[i-20]:
                    state={"start":i,"swept":ceiling,"extreme":l.iloc[i-10:i].min(),"level":ceiling,"stage":"BOS","bos_i":i,"bos_level":ceiling,"events":[("Continuation BOS",i)]}
                continue
            floor=l.iloc[i-20:i].min()
            if l.iloc[i]<floor and c.iloc[i]>floor:
                state={"start":i,"swept":floor,"extreme":l.iloc[i],"level":h.iloc[i-10:i].max(),"stage":"SWEEP","events":[("Sweep",i)]}
            continue
        stage=state["stage"]
        if stage=="SWEEP" and c.iloc[i]>state["level"] and c.iloc[i]-o.iloc[i]>.7*atr.iloc[i]:
            state.update(stage="CHOCH",break_i=i,impulse=h.iloc[i],pullback=False)
            state["events"].append(("CHoCH proxy",i))
            if model=="Early reversal":
                state.update(stage="RETEST",entry_i=i,entry=c.iloc[i],stop=state["extreme"]-.2*atr.iloc[i])
                state["events"].append(("Early reversal",i))
        elif stage=="CHOCH":
            if c.iloc[i]<o.iloc[i]: state["pullback"]=True
            if state["pullback"] and c.iloc[i]>state["impulse"] and c.iloc[i]-o.iloc[i]>.7*atr.iloc[i]:
                state.update(stage="BOS",bos_i=i,bos_level=state["impulse"])
                state["events"].append(("BOS proxy",i))
                if l.iloc[i]>h.iloc[i-2]:
                    state["fvg"]=(h.iloc[i-2],l.iloc[i])
                opposite=[j for j in range(max(state["break_i"],i-10),i) if c.iloc[j]<o.iloc[j]]
                if opposite:
                    j=opposite[-1]; state["ob"]=(l.iloc[j],h.iloc[j])
                if model=="Momentum" and rv.iloc[i]>=adaptive.iloc[i]:
                    state.update(stage="RETEST",entry_i=i,entry=c.iloc[i],stop=state["extreme"]-.2*atr.iloc[i])
                    state["events"].append(("Momentum",i))
        elif stage=="BOS":
            zones=[state[k] for k in ("ob","fvg") if k in state]
            if zones and c.iloc[i]<min(z[0] for z in zones):
                state=None; continue
            if model!="Strict" and "fvg" not in state and l.iloc[i]>h.iloc[i-2]:
                state["fvg"]=(h.iloc[i-2],l.iloc[i])
                state["fvg_created"]=i
            rejected={k for k in ("ob","fvg") if k in state and i>state.get(k+"_created",state["bos_i"]) and l.iloc[i]<=state[k][1] and h.iloc[i]>=state[k][0] and c.iloc[i]>state[k][1] and c.iloc[i]>o.iloc[i]}
            if model=="Sequential retest":
                seen=state.setdefault("rejected",set())
                for k in ("ob","fvg"):
                    if k in state and c.iloc[i]<state[k][0]: seen.discard(k)
                seen.update(rejected)
            valid=(model=="Strict" and len(zones)==2 and all(l.iloc[i]<=z[1] and h.iloc[i]>=z[0] and c.iloc[i]>z[1] for z in zones) and c.iloc[i]>o.iloc[i] and rv.iloc[i]>=1.2) or (model=="FVG retest" and "fvg" in rejected) or (model=="OB retest" and "ob" in rejected) or (model=="Sequential retest" and state.get("rejected")=={"ob","fvg"} and bool(rejected) and rv.iloc[i]>=1.2)
            if model=="Continuation":
                level=state["bos_level"]
                valid=l.iloc[i]<=level and c.iloc[i]>level and c.iloc[i]>o.iloc[i] and rv.iloc[i]>=adaptive.iloc[i]
            if valid:
                state.update(stage="RETEST",entry_i=i,entry=c.iloc[i],stop=state["extreme"]-.2*atr.iloc[i])
                state["events"].append(("OB + FVG rejection" if model=="Strict" else model,i))
        elif stage=="RETEST":
            if i-state["entry_i"]>4 or l.iloc[i]<=state["stop"] or h.iloc[i]>=state["entry"]+2*(state["entry"]-state["stop"]): state=None
    if not state: return {"Direction":"Long" if side==1 else "Short","Stage":"WAIT"}
    out={"Direction":"Long" if side==1 else "Short","Stage":state["stage"],"Sweep price":side*state["extreme"],"Events":", ".join(x[0] for x in state["events"])}
    out["Model"]=model
    out["Strategy ID"]=strategy_id(model)
    out["Strategy version"]="2.0"
    out["Adaptive RVOL threshold"]=round(float(adaptive.iloc[-1]),2) if pd.notna(adaptive.iloc[-1]) else None
    out["Swept level"]=side*state["swept"]
    out["Invalidation"]=side*state["extreme"]
    out["Sweep UTC"]=pd.to_datetime(q.timestamp.iloc[state["start"]],unit="s",utc=True)
    out["Last event UTC"]=pd.to_datetime(q.timestamp.iloc[state["events"][-1][1]],unit="s",utc=True)
    out["Age (candles)"]=len(q)-1-state["events"][-1][1]
    out["Latest RVOL"]=round(float(rv.iloc[-1]),2) if pd.notna(rv.iloc[-1]) else None
    if "break_i" in state: out["CHoCH level"]=side*state["level"]
    if "bos_level" in state: out["BOS level"]=side*state["bos_level"]
    for key in ("ob","fvg"):
        if key in state:
            lo,hi=sorted(side*x for x in state[key])
            out[key.upper()+" zone"]=f"{lo:,.2f} – {hi:,.2f}"
    if state["stage"]=="RETEST":
        out["Retest RVOL"]=round(float(rv.iloc[state["entry_i"]]),2)
        entry=state["entry"]; risk=entry-state["stop"]
        if risk>0:
            out.update({"Reference entry":side*entry,"Stop":side*state["stop"],"TP1":side*(entry+risk),"TP2":side*(entry+2*risk),"TP3":side*(entry+3*risk),"Signal UTC":str(pd.to_datetime(q.timestamp.iloc[state["entry_i"]],unit="s",utc=True))})
    return out


def context_features(d):
    c,h,l,o,v=(d[k] for k in ("close","high","low","open","volume"))
    tr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
    atr=tr.rolling(14).mean()
    efficiency=abs(c.iloc[-1]-c.iloc[-21])/max(float(c.diff().abs().tail(20).sum()),1e-12)
    regime="Trending" if efficiency>=.45 else "Range" if efficiency<=.25 else "Mixed"
    lo,hi=float(l.tail(50).min()),float(h.tail(50).max())
    location=(float(c.iloc[-1])-lo)/max(hi-lo,1e-12)
    prior_hi=h.iloc[-21:-1].max(); prior_lo=l.iloc[-21:-1].min()
    sfp="Bearish" if h.iloc[-1]>prior_hi and c.iloc[-1]<prior_hi else "Bullish" if l.iloc[-1]<prior_lo and c.iloc[-1]>prior_lo else "None"
    rv=v/v.shift().rolling(20).median()
    absorption=bool(rv.iloc[-1]>=1.5 and abs(c.iloc[-1]-o.iloc[-1])<=.25*atr.iloc[-1])
    delta=c.diff(); gain=delta.clip(lower=0).rolling(14).mean(); loss=(-delta.clip(upper=0)).rolling(14).mean()
    rsi=100*gain/(gain+loss)
    # Window extrema proxy, not confirmed pivot divergence.
    divergence="Bullish proxy" if l.iloc[-1]<l.iloc[-21:-1].min() and rsi.iloc[-1]>rsi.iloc[-21:-1].min() else "Bearish proxy" if h.iloc[-1]>h.iloc[-21:-1].max() and rsi.iloc[-1]<rsi.iloc[-21:-1].max() else "None"
    inverse="None"
    for j in range(max(2,len(d)-50),len(d)-1):
        if l.iloc[j]>h.iloc[j-2] and c.iloc[-2]>=h.iloc[j-2] and c.iloc[-1]<h.iloc[j-2]: inverse="Bearish gap break proxy"
        if h.iloc[j]<l.iloc[j-2] and c.iloc[-2]<=l.iloc[j-2] and c.iloc[-1]>l.iloc[j-2]: inverse="Bullish gap break proxy"
    return {"Regime":regime,"Range location":"Premium" if location>.5 else "Discount" if location<.5 else "Equilibrium","SFP":sfp,"iFVG":inverse,"Absorption proxy":"Detected" if absorption else "None","RSI divergence":divergence}

def render_signal_cards(rows, selected, readiness, current_price=None, asset="BTC"):
    css = """<style>
    .v8-tf{display:inline-block;padding:4px 10px;border:1px solid #67e8f9;border-radius:7px;background:#12384b;color:#67e8f9;font-weight:750;box-shadow:0 0 10px #22d3ee55;font-size:13px}.v8-tfbar{display:flex;align-items:center;gap:8px;margin:8px 0 12px;color:#b4c8da}.v8-unified{border:0;border-radius:0;background:#0a1c2c;padding:4px;color:#e2edf9}.v8-unified .v8-shared{display:block;border:0;border-bottom:1px solid #31516a;border-radius:0;padding:2px 4px 4px;margin:0}.v8-unified .v8-card{border:0;border-radius:0;padding:6px;background:transparent}.v8-unified .v8-card+ .v8-card{border-left:1px solid #31516a}.v8-unified .v8-center{margin:3px 0}.v8-unified .v8-radar{width:48px;height:48px}.v8-unified .v8-steps{margin:4px 0}.v8-unified .v8-card p{margin:4px 0}.v8-unified .v8-card details{margin-top:6px}@media(max-width:750px){.v8-unified .v8-card+ .v8-card{border-left:0;border-top:1px solid #31516a}}.v8-signals{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;font-family:system-ui;color:#e2edf9}
    .v8-card{border:1px solid var(--c);border-radius:14px;padding:16px;background:radial-gradient(ellipse at top right,color-mix(in srgb,var(--c) 12%,transparent),transparent 65%),#0a1c2c;min-width:0}
    .v8-head,.v8-center{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap}.v8-head{color:var(--c);font-weight:700}.v8-center{margin:18px 0}.v8-price{font-size:26px;font-weight:750;color:var(--c)}.v8-card small{color:#b4c8da}.v8-status{color:#fbbf24;font-size:12px}
    .v8-radar{position:relative;width:96px;height:96px;border-radius:50%;overflow:hidden;background:repeating-radial-gradient(circle,transparent 0 13px,#31516a66 14px 15px);border:1px solid #31516a}.v8-radar:before{content:"";position:absolute;inset:0;background:conic-gradient(transparent 65%,color-mix(in srgb,var(--c) 45%,transparent));animation:v8spin 5s linear infinite}.v8-radar svg,.v8-radar b{position:absolute;inset:0;width:100%;height:100%}.v8-radar b{display:grid;place-items:center;color:var(--c);font-size:22px}
    .v8-steps{display:flex;gap:4px;margin:14px 0}.v8-step{flex:1;text-align:center;font-size:12px;color:#b4c8da}.v8-dot{display:grid;place-items:center;width:22px;height:22px;border-radius:50%;border:1px solid #39536b;background:#10283b;margin:0 auto 3px}.v8-done .v8-dot{background:var(--c);color:#061421;box-shadow:0 0 10px var(--c)}.v8-next .v8-dot{border-color:#fbbf24;color:#fbbf24;animation:v8pulse 2s infinite}.v8-bar{height:5px;background:#263c50;border-radius:6px;overflow:hidden}.v8-fill{height:100%;background:repeating-linear-gradient(110deg,var(--c) 0 12px,#ffffff66 12px 16px,var(--c) 16px 25px);background-size:50px 100%;animation:v8flow 2s linear infinite}.v8-card details{margin-top:14px;color:#b4c8da}.v8-card summary{cursor:pointer;color:#67e8f9}.v8-evidence{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;margin-top:10px}.v8-evidence div{overflow-wrap:anywhere}.v8-evidence b{display:block;color:#e2edf9;font-size:13px}
    .v8-current{margin-top:8px}.v8-current b{display:block;color:#67e8f9;font-size:20px}.v8-trade{display:grid;grid-template-columns:repeat(auto-fit,minmax(105px,1fr));gap:6px;margin:10px 0}.v8-trade div{background:#091522;border:1px solid #31516a;border-radius:8px;padding:8px}.v8-trade b{display:block;font-size:16px}.v8-trade small{font-size:12px}
    .v8-shared{display:grid;grid-template-columns:minmax(140px,1fr) minmax(0,5fr);gap:12px;align-items:center;background:#0a1c2c;border:1px solid #31516a;border-radius:12px;padding:12px;margin-bottom:10px;color:#e2edf9}.v8-shared strong{display:block;color:#67e8f9;font-size:25px}.v8-shared small{color:#b4c8da}.v8-summary-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}.v8-summary .v8-trade{grid-template-columns:repeat(5,minmax(0,1fr));margin:5px 0}.v8-summary .v8-trade div{padding:5px;overflow-wrap:anywhere}.v8-summary .v8-trade b{font-size:13px}@media(max-width:1000px){.v8-shared,.v8-summary-grid{grid-template-columns:1fr}}
    @keyframes v8spin{to{transform:rotate(360deg)}}@keyframes v8pulse{50%{opacity:.5;box-shadow:0 0 10px currentColor}}@keyframes v8flow{to{background-position:50px 0}}@media(max-width:750px){.v8-signals{grid-template-columns:1fr}}@media(prefers-reduced-motion:reduce){.v8-card *,.v8-radar:before{animation:none!important}}
    </style>"""
    cards=[]
    for r in rows:
        if r["Timeframe"] != selected: continue
        direction=r["Direction"]
        color="#34d399" if direction=="Long" else "#fb7185"
        n={"WAIT":0,"SWEEP":1,"CHOCH":2,"BOS":3,"RETEST":4}.get(r["Stage"],0)
        plan=readiness.get(direction)
        ready=bool(plan)
        if n==4 and ready: n=5
        price=r.get("Sweep price")
        price_text=format(price,",.2f") if price is not None else "Waiting for liquidity sweep"
        steps=[]
        for i,label in enumerate(("Sweep","CHoCH","BOS","Retest","Entry")):
            cls="v8-done" if i<n else "v8-next" if i==n else ""
            mark="✓" if i<n else "◷" if i==n else "·"
            steps.append(f'<div class="v8-step {cls}"><div class="v8-dot">{mark}</div>{label}</div>')
        evidence=[]
        for key,value in r.items():
            if key in ("Timeframe","Direction","Stage"): continue
            evidence.append(f'<div><small>{escape(key)}</small><b>{escape(str(value))}</b></div>')
        next_text=("Liquidity sweep","CHoCH proxy","BOS proxy","OB + FVG retest with volume","Multi-timeframe alignment","Research candidate")[n]
        status=f"PAPER SETUP · {selected}" if ready else "WAIT"
        trade_html=""
        if ready:
            trade_html='<div class="v8-trade">'+ "".join(f'<div><small>{label}</small><b style="color:{accent}">${plan[key]:,.2f}</b></div>' for label,key,accent in (("ENTRY · 15M","Reference entry","#67e8f9"),("STOP LOSS","Stop","#fb7185"),("TP1 · 1R","TP1","#34d399"),("TP2 · 2R","TP2","#34d399"),("TP3 · 3R","TP3","#34d399")))+'</div><small>Research reference levels · not execution quotes</small>'
        title="BULLISH SETUP" if direction=="Long" else "BEARISH SETUP"
        cards.append(f'<article class="v8-card" style="--c:{color}"><div class="v8-head"><span>{title}</span><span class="v8-status">{status}</span></div><div class="v8-center"><div><small>LIQUIDITY SWEEP · {selected}</small><div class="v8-price">{price_text}</div><small>Closed-candle structure</small></div><div class="v8-radar"><svg viewBox="0 0 100 100"><circle cx="50" cy="50" r="43" fill="none" stroke="{color}" stroke-width="4" stroke-dasharray="{n*54} 270" transform="rotate(-90 50 50)"/></svg><b>{n}/5</b></div></div><div class="v8-steps">{"".join(steps)}</div><div class="v8-bar"><div class="v8-fill" style="width:{n*20}%"></div></div><p>{next_text}</p><details><summary>Inspect signal evidence</summary><div class="v8-evidence">{"".join(evidence) or "No active setup"}</div></details></article>')
    current_text=f"${current_price:,.2f}" if current_price is not None else "Unavailable"
    summaries=[]
    for direction in ("Long","Short"):
        plan=readiness.get(direction)
        if not plan: continue
        accent="#34d399" if direction=="Long" else "#fb7185"
        name=("Bullish" if direction=="Long" else "Bearish")+" SMC reversal · 15M OB + FVG retest" if plan else direction+" · awaiting confirmation"
        levels="".join(f'<div><small>{label}</small><b style="color:{color}">{format(plan[key],",.2f") if plan else "Pending"}</b></div>' for label,key,color in (("Entry · USD","Reference entry","#67e8f9"),("SL · USD","Stop","#fb7185"),("TP1 · USD","TP1","#34d399"),("TP2 · USD","TP2","#34d399"),("TP3 · USD","TP3","#34d399")))
        summaries.append(f'<div class="v8-summary"><b style="color:{accent}">{name}</b><div class="v8-trade">{levels}</div></div>')
    summary_html="".join(summaries) or '<small>No confirmed entry · monitoring structure</small>'
    header=f'<div class="v8-shared" style="display:flex;align-items:center;flex-wrap:wrap;gap:16px"><div><small>{escape(asset)}/USD · Current price</small><strong>{current_text}</strong></div><div style="flex:1;min-width:180px" class="v8-summary-grid">{summary_html}</div></div>'
    st.html(css+'<section class="v8-unified">'+header+'<div class="v8-signals">'+''.join(cards)+'</div></section>')
    with st.expander("Signal methodology and data source"):
        st.caption(f"Bitstamp {asset}USD spot reference. Causal closed-candle structure proxies, not validated SMC or executable futures quotes.")
        st.caption("Animation is decorative; progress reflects detected stages, not probability or live tick activity.")

@st.cache_data(ttl=5,show_spinner=False)
def spot_quote(asset):
    if asset.endswith("USDT"):
        from altcoin_market_data import quote
        return quote(asset)
    if asset not in ("BTC","ETH","SOL","ZEC"): return None
    try:
        response=requests.get(f"https://www.bitstamp.net/api/v2/ticker/{asset.lower()}usd/",timeout=5)
        response.raise_for_status()
        data=response.json()
        price=float(data["last"])
        if math.isfinite(price) and price>0 and -60<=time.time()-float(data["timestamp"])<=120:
            return price
    except (requests.RequestException,ValueError,KeyError,TypeError):
        pass
    return None

def paper_history_counts(records, sid, direction, timeframe):
    """Lifetime retained forward-paper fills for one configuration, side and timeframe."""
    from dashboard_state_v2 import performance
    trades=[row for row in records if row.get("mode")=="Forward paper"
            and row.get("side")==direction and row.get("timeframe")==timeframe
            and str(row.get("strategy","")).split(" ",1)[0]==sid]
    counts=performance(trades)
    passed,failed,opened=(counts[k] for k in ("PASS","FAIL","OPEN"))
    other=sum(v for k,v in counts["exceptions"].items() if k!="UNFILLED_ENTRY")
    return passed+failed+opened+other,passed,failed,opened,other

def paper_history_stats(records, sid, direction, timeframe):
    executed, passed, failed, opened, other = paper_history_counts(records, sid, direction, timeframe)
    rate = f"{100*passed/(passed+failed):.1f}%" if passed+failed else "—"
    return (f'<div class="history-strip" title="Retained forward paper history; selected timeframe and side. Pass = TP2, fail = SL.">'
            f'<span>Executed <b>{passed+failed+opened}</b></span><span>Pass <b style="color:#34d399">{passed}</b></span>'
            f'<span>Fail <b style="color:#fb7185">{failed}</b></span><span>Open <b>{opened}</b></span>'
            f'<span>Win rate <b>{rate}</b></span></div>')

def paper_quote_state(trade, quote, direction):
    """Live marks are informational; only the ledger can close a trade."""
    try:
        p, stop, target = (float(v) for v in (quote, trade["stop"], trade["tp2_price"]))
        if not all(math.isfinite(v) and v > 0 for v in (p, stop, target)):
            return "QUOTE_UNAVAILABLE"
        if direction == "Long" and stop < target:
            return "STOP_CROSSED" if p <= stop else "TARGET_CROSSED" if p >= target else "LIVE"
        if direction == "Short" and target < stop:
            return "STOP_CROSSED" if p >= stop else "TARGET_CROSSED" if p <= target else "LIVE"
    except (TypeError, ValueError, KeyError, OverflowError):
        pass
    return "QUOTE_UNAVAILABLE"

def paper_pnl_meter(trade, quote, direction, asset="BTC", label="Gross P&amp;L"):
    """Gross mark-to-market P&L using the same fixed unit sizing as Performance."""
    try:
        entry, stop, target, price = (float(v) for v in (trade["entry"], trade["stop"], trade["tp2_price"], quote))
        sign = 1 if direction == "Long" else -1
        risk, reward = sign*(entry-stop), sign*(target-entry)
        if not all(math.isfinite(v) and v > 0 for v in (entry, stop, target, price, risk, reward)):
            raise ValueError("Invalid levels")
        state = paper_quote_state(trade, price, direction)
        if state != "LIVE":
            return '<small>Live mark crossed SL/TP; awaiting verified ledger exit</small>' if state != "QUOTE_UNAVAILABLE" else '<small>Live P&amp;L unavailable</small>'
        delta = sign*(price-entry)
        ratio = delta/(reward if delta >= 0 else risk)
        pos = 50+50*max(-1,min(1,ratio))
        # Intensify only the active side as price approaches its target (profit) or stop (loss).
        proximity = max(0.0, min(1.0, ratio if delta >= 0 else -ratio))
        heat = 1.12 + 0.88*proximity
        glow = 4.0 + 10.0*proximity
        color = "#39ef85" if delta > 0 else "#ff6474" if delta < 0 else "#d5e2ed"
        meter_color = "#00ff66" if delta > 0 else "#ff2020" if delta < 0 else "#a6bacc"
        quantity = 10.0/entry if asset.endswith("USDT") else {"BTC":0.1,"ETH":10,"SOL":10,"ZEC":10}.get(asset)
        usd = f'{chr(36)}{delta*quantity:+,.2f}' if quantity is not None else "USD n/a"
        reaction = "😎" if delta > 0 else "😭" if delta < 0 else "•"
        energy = f'<div class="reaction-track"><i class="reaction-fill" style="left:{min(50,pos):.2f}%;width:{abs(pos-50):.2f}%"></i><span class="reaction-marker" style="left:{pos:.2f}%"><span>{reaction}</span></span></div>'
        return f'<div style="--pnl:{color};--meter:{meter_color};--pnl-heat:{heat:.2f};--pnl-glow:{glow:.1f}px"><div class="pnl-row"><span>{label} · <b style="color:{color}">{usd}</b></span><b style="color:{color}">{100*delta/entry:+.2f}%</b><b style="color:{color}">{delta/risk:+.2f}R</b></div>{energy}<div class="pnl-labels"><span>SL</span><span>ENTRY</span><span>TP</span></div></div>'
    except (TypeError, ValueError, KeyError, OverflowError):
        return '<small>Live P&amp;L unavailable</small>'

@st.cache_data(ttl=120,show_spinner=False,max_entries=128)
def cached_signal_groups(frame,htf):
    # Selected-asset candles only; HTF context is derived from the same asset.
    return {"Long" if side==1 else "Short":[detect(frame,side,model,htf) for model in MODELS] for side in (1,-1)}

def render(daily, current_price=None, asset="BTC"):
    if current_price is None:
        current_price=spot_quote(asset)
    with st.container(border=True,key=f"reversal_unified_frame_{asset}"):
        import json
        st.markdown(f"**{asset} Reversal & Entry Intelligence**")
        steps={"1W":604800,"1D":86400,"12H":43200,"6H":21600,"4H":14400,"1H":3600,"30M":1800,"15M":900,"5M":300,"1M":60}
        liquidity_contexts={}
        biases={}
        from concurrent.futures import ThreadPoolExecutor
        def fetch_context(item):
            tf,step=item
            try:
                return tf,candles(step,asset)
            except Exception:
                return tf,None
        with ThreadPoolExecutor(max_workers=4) as pool:
            for tf,frame in pool.map(fetch_context,steps.items()):
                if frame is not None:
                    liquidity_contexts[tf]=frame
                    biases[tf]=structure_bias(frame)
                else:
                    biases[tf]="Unavailable"
        selection_key=f"reversal_chart_frame_v9_{asset}"
        if st.session_state.get(selection_key) not in steps:
            st.session_state[selection_key]="4H"
        cols=st.columns(len(steps),gap="small")
        palette={"bullish":("#102d24","#86efac","↑"),"bearish":("#351d26","#fda4af","↓"),"mixed":("#30291a","#fde68a","↔")}
        styles=[]
        for col,(tf,bias) in zip(cols,biases.items()):
            bg,fg,arrow=palette.get(str(bias).lower(),("#273244","#cbd5e1","–"))
            key=f"tf_pick_{asset}_{tf}"
            with col, st.container(key=key):
                st.button(f"{arrow} {tf}",key=key+"_button",help=f"{tf}: {bias} (closed candles)",use_container_width=True,on_click=lambda t=tf: st.session_state.update({selection_key:t}))
            active=st.session_state[selection_key]==tf
            outline="3px solid #67e8f9" if active else f"1px solid {fg}99"
            glow="0 0 12px #22d3ee99, inset 0 0 0 1px #67e8f9" if active else "none"
            if active: bg="#164e63"
            styles.append(f".st-key-{key} button, .st-key-{key} [data-testid='stBaseButton-secondary'] {{background:{bg}!important;color:{fg}!important;border:{outline}!important;box-shadow:{glow}!important;min-height:42px;font-weight:700}} .st-key-{key} button p {{color:{fg}!important}}")
        st.html("<style>"+"".join(styles)+"</style>")
        selected=st.session_state[selection_key]
        st.caption("Closed candles · ↑ Bullish · ↓ Bearish · ↔ Mixed · – Unavailable")
        from dashboard_ledger_router_v2 import read_records
        active=[]
        records=[]
        try:
            records=read_records(asset)
            active=[x for x in records if x.get("timeframe")==selected and x.get("mode")=="Forward paper" and x.get("filled") is True and x.get("status")=="PENDING"]
        except Exception as exc:
            st.warning("Paper position snapshot unavailable: "+type(exc).__name__)
        try:
            frames={selected:liquidity_contexts[selected]}
        except Exception as e:
            st.warning(f"{selected} candles unavailable: {e}")
            return
        rows=[]
        confirmed=[]
        groups={}
        higher=sorted((s,k) for k,s in steps.items() if s>steps[selected] and k in liquidity_contexts)
        htf=liquidity_contexts[higher[0][1]] if higher else None
        groups=cached_signal_groups(frames[selected],htf)
        confirmed=[c for candidates in groups.values() for c in candidates if "Reference entry" in c]
        # Shared helpers are defined in this module to avoid deployment import races.
        for direction,candidates in groups.items():
            if any("Reference entry" in c for c in candidates):
                st.caption(direction+" reference signals: "+alignment(selected,direction,biases))
        from smc_strategy_registry import configuration_ids
        from adaptive_smc_rsi import confirmations
        registered=configuration_ids()
        st.caption(f"Automatic paper research · {len(registered)} configurations · {selected} · adaptive experimental")
        @st.fragment(run_every=15)
        def directional_panels():
            quote=spot_quote(asset)
            try:
                records=read_records(asset)
            except Exception:
                st.warning("Paper ledger unavailable; counts withheld")
                return
            active=[x for x in records if x.get("timeframe")==selected and x.get("mode")=="Forward paper" and x.get("filled") is True and x.get("status")=="PENDING"]
            def within_levels(stop,target,direction):
                try:
                    p=float(quote); s=float(stop); t=float(target)
                    return s<p<t if direction=="Long" else t<p<s
                except (TypeError,ValueError):
                    return False
            panels=[]
            for direction,candidates in groups.items():
                accent="#34d399" if direction=="Long" else "#fb7185"
                ready=[(m,c) for m,c in zip(MODELS,candidates) if "Reference entry" in c]
                watching=sum(c["Stage"]!="WAIT" and "Reference entry" not in c for c in candidates)
                locked_ids={str(x.get("strategy","")).split(" ",1)[0] for x in active}
                ready=[]  # Reference observations are not executed positions.
                positions=[x for x in active if x.get("side")==direction]
                awaiting=sum(paper_quote_state(x,quote,direction) in ("STOP_CROSSED","TARGET_CROSSED") for x in positions)
                unavailable=sum(paper_quote_state(x,quote,direction)=="QUOTE_UNAVAILABLE" for x in positions)
                confirmed_ids=({strategy_id(m) for m,c in ready} | {str(x.get("strategy","")).split(" ",1)[0] for x in positions}) & registered
                tiles=[]
                def rank(sid):
                    _, passed, failed, _, _ = paper_history_counts(records, sid, direction, selected)
                    closed = passed + failed
                    return (closed > 0, passed / closed if closed else 0, closed)
                shown=set()
                for x in sorted(positions,key=lambda x:x.get("filled_at") or 0):
                    sid=str(x.get("strategy","")).split(" ",1)[0]
                    if sid in shown: continue
                    shown.add(sid)
                    extra=sum(str(y.get("strategy","")).split(" ",1)[0]==sid for y in positions)-1
                    stamp=pd.to_datetime(x.get("filled_at"),unit="s",utc=True).tz_convert("America/Chicago")
                    meta=f'OPEN PAPER TRADE · {stamp:%m/%d %H:%M %Z} · {x.get("htf_alignment","Not classified")} · v{x.get("version","Unknown")}'
                    if extra: meta+=f" · {extra} additional legacy open trade(s) in Performance"
                    tiles.append((rank(sid), f'<div class="auto-trade"><div class="auto-trade-head"><b>{escape(str(x["strategy"]))}</b>{paper_history_stats(records, sid, direction, selected)}</div><small>{escape(meta)}</small><div class="auto-levels">'+''.join(f'<span><small>{label}</small><b>{float(x[key]):,.2f}</b></span>' for label,key in (("ENTRY","entry"),("SL","stop"),("TARGET","tp2_price")))+'</div>'+paper_pnl_meter(x, quote, direction, asset)+'</div>'))
                for m,c in ready:
                    c=dict(c)
                    c["TP2"]=cost_target(float(c["Reference entry"]),float(c["Stop"]),1 if direction=="Long" else -1) or float("nan")
                    ref_trade={"entry":c["Reference entry"],"stop":c["Stop"],"tp2_price":c["TP2"]}
                    tiles.append((rank(strategy_id(m)), f'<div class="auto-trade"><div class="auto-trade-head"><b>{escape(m)}</b>{paper_history_stats(records, strategy_id(m), direction, selected)}</div><small>{escape(str(c.get("Strategy ID",strategy_id(m))))} · Reference signal · mark-to-market only, not a filled trade</small><div class="auto-levels">'+''.join(f'<span><small>{label}</small><b>{float(c[key]):,.2f}</b></span>' for label,key in (("ENTRY","Reference entry"),("SL","Stop"),("TP · net 2R est.","TP2")))+'</div>'+paper_pnl_meter(ref_trade, quote, direction, asset, "Reference P&amp;L")+'</div>'))
                details=''.join(f'<div class="auto-detail"><span>{escape(m)}</span><b>{escape(str(c["Stage"]))}</b></div>' for m,c in zip(MODELS,candidates))
                panels.append(f'<section class="auto-panel" style="--accent:{accent}"><header><b>{direction.upper()} INTELLIGENCE</b><span class="auto-pulse"></span></header><div class="auto-summary"><strong>{len(confirmed_ids)}/{len(registered)}</strong><span>Active paper strategies</span></div><div class="auto-track"><i style="width:{100*len(confirmed_ids)/max(1,len(registered)):.1f}%"></i></div>'+(''.join(html for _, html in sorted(tiles, key=lambda item: item[0], reverse=True)) if tiles else '<p>Monitoring · no active paper entry</p>')+(f'<p>{awaiting} position(s) awaiting ledger reconciliation</p>' if awaiting else '')+(f'<p>{unavailable} position(s) with live quote unavailable</p>' if unavailable else '')+'</section>')
            st.html("""<style>
            .auto-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));align-items:start;gap:10px;color:#dce9f4;font:14px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;font-variant-numeric:tabular-nums}
            .auto-panel{background:#0c2030;border:1px solid #294456;border-top:2px solid var(--accent);border-radius:9px;padding:12px;min-width:0}
            .auto-panel header,.auto-detail{display:flex;justify-content:space-between;align-items:center;gap:8px}
            .auto-panel header,.auto-summary strong{color:var(--accent)}.auto-panel header b{font-size:14px;font-weight:600}.auto-trade>b{font-size:14px;font-weight:600}.auto-levels b{font-size:15px;font-weight:600}
            .auto-pulse{width:9px;height:9px;border-radius:50%;background:var(--accent);animation:auto-pulse 1.8s infinite}
            @keyframes auto-pulse{50%{opacity:.35;box-shadow:0 0 12px var(--accent)}}
            .auto-summary{display:flex;align-items:center;gap:12px;margin:9px 0}.auto-summary strong{font-size:27px}.auto-summary span,.auto-panel small{color:#a6bacc;font-size:11px}
            .auto-track{height:5px;background:#294456;border-radius:6px;overflow:hidden}.auto-track i{display:block;height:100%;background:repeating-linear-gradient(120deg,var(--accent) 0 12px,#294456 12px 17px);background-size:34px 100%;animation:auto-flow 1.5s linear infinite}
            @keyframes auto-flow{to{background-position:34px 0}}
            .auto-trade{border:1px solid #294456;border-radius:8px;padding:12px;margin:10px 0}.auto-trade small{display:block}.auto-levels{display:grid;grid-template-columns:repeat(3,1fr);gap:5px;margin-top:6px}.auto-levels b{color:var(--accent)}
            .auto-trade-head{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px 12px;margin-bottom:5px}.auto-trade-head>b{font-size:14px;font-weight:650;min-width:0;overflow-wrap:anywhere;color:#f1f5f9}.history-strip{display:flex;flex-wrap:wrap;gap:5px;align-items:center}.history-strip span{display:flex;align-items:center;gap:5px;white-space:nowrap;border:1px solid #385366;border-radius:5px;background:#142b3b;padding:3px 6px;font-size:11px;line-height:1.35;color:#c4d4df}.history-strip b{color:#f1f5f9;font-size:12px;font-weight:700;font-variant-numeric:tabular-nums}
            .reaction-track{height:6px;position:relative;margin:18px 9px 7px;border-radius:5px;background:linear-gradient(90deg,#d93845 0%,#85323e 49.5%,#24694a 50.5%,#24b85b 100%)}.reaction-track:after{content:"";position:absolute;left:50%;top:-2px;height:10px;border-left:1px solid #a6bacc}.reaction-fill{position:absolute;height:100%;border-radius:5px;background:var(--meter);box-shadow:0 0 var(--pnl-glow) var(--meter);transition:left .4s,width .4s}.reaction-marker{position:absolute;top:50%;transform:translate(-50%,-65%);z-index:2;transition:left .4s;font-size:19px;line-height:1;filter:drop-shadow(0 0 3px var(--meter))}.reaction-marker span{display:block;animation:reaction-bob 1.6s ease-in-out infinite}@keyframes reaction-bob{50%{transform:translateY(-3px)}}@media(prefers-reduced-motion:reduce){.reaction-marker span{animation:none}}.pnl-row{display:flex;justify-content:space-between;align-items:center;font-size:12px;margin-top:8px;color:#d5e2ed;font-weight:500;font-variant-numeric:tabular-nums}.pnl-row b{font-size:14px;font-weight:700;letter-spacing:.15px}.pnl-track{height:4px;position:relative;background:linear-gradient(90deg,#d93845 0%,#9f2939 49.5%,#187e46 50.5%,#24b85b 100%);border-radius:4px;margin:5px 0}.pnl-track:after{content:"";position:absolute;left:50%;height:8px;top:-2px;border-left:1px solid #a6bacc}.pnl-fill{position:absolute;height:4px;border-radius:4px;background:repeating-linear-gradient(120deg,var(--meter,var(--pnl)) 0 6px,#ffffff88 6px 9px);background-size:18px 100%;filter:brightness(var(--pnl-heat,1)) saturate(1.5);box-shadow:0 0 var(--pnl-glow,5px) var(--meter,var(--pnl));animation:auto-flow 1.5s linear infinite}.pnl-dot{position:absolute;top:-2px;width:8px;height:8px;border-radius:50%;transform:translateX(-50%);background:var(--meter,var(--pnl));filter:brightness(var(--pnl-heat,1));box-shadow:0 0 var(--pnl-glow,5px) var(--meter,var(--pnl))}.pnl-labels{display:flex;justify-content:space-between;font-size:9px;color:#a6bacc}@media(prefers-reduced-motion:reduce){.pnl-fill{animation:none}}
            .auto-panel details{margin-top:8px}.auto-detail{padding:4px 0;border-bottom:1px solid #294456}.auto-panel p{margin:8px 0;color:#a6bacc}
            @media(max-width:650px){.auto-grid{grid-template-columns:1fr}}@media(prefers-reduced-motion:reduce){.auto-pulse,.auto-track i{animation:none}}
            </style><div class="auto-grid">"""+''.join(panels)+"</div>")
        directional_panels()
        st.caption("Only filled paper trades within their live stop/target range appear here. Boundary crossings await ledger reconciliation; reference signals are excluded.")
        with st.expander("Market context & setup diagnostics"):
            st.json(context_features(frames[selected]))
            st.caption("Experimental context proxies; not entry requirements or calibrated probabilities.")
    with st.container(border=True):
        st.markdown("**Interactive price chart**")
        load_chart=st.checkbox("Load interactive chart",value=False,key=f"load_price_chart_{asset}",help="Enable only when needed. Chart rendering and overlays are skipped while disabled.")
        if not load_chart:
            st.caption("Chart paused to improve dashboard responsiveness. Enable to view candles, liquidity and strategy levels.")
        else:
            try:
                import plotly.graph_objects as go
                f=frames[selected].tail(160)
                dates=pd.to_datetime(f.timestamp,unit="s",utc=True)
                fig=go.Figure(go.Candlestick(x=dates,open=f.open,high=f.high,low=f.low,close=f.close,name=f"{asset}USD",increasing=dict(line=dict(color="#089981",width=1),fillcolor="#089981"),decreasing=dict(line=dict(color="#f23645",width=1),fillcolor="#f23645")))
                import re
                seen=set()
                # Independent historical sweep drawings, using only preceding closed bars.
                prior_high=f.high.shift(1).rolling(20).max()
                prior_low=f.low.shift(1).rolling(20).min()
                for mask,levels,wicks,label,color in (
                    ((f.high>prior_high)&(f.close<prior_high),prior_high,f.high,"BSL Sweep","#fb7185"),
                    ((f.low<prior_low)&(f.close>prior_low),prior_low,f.low,"SSL Sweep","#34d399")):
                    positions=[i for i,hit in enumerate(mask) if hit][-1:]
                    for i in positions:
                        y=float(levels.iloc[i])
                        x=dates.iloc[i]
                        fig.add_trace(go.Scatter(x=[x],y=[float(wicks.iloc[i])],mode="markers",marker=dict(color=color,size=12,symbol="circle",opacity=.85,line=dict(color="#0c1726",width=1.5)),hovertemplate=f"{label}<br>Swept level: {y:,.2f}<br>Wick: {float(wicks.iloc[i]):,.2f}<extra></extra>",showlegend=False))
                for direction,candidates in groups.items():
                    color="#34d399" if direction=="Long" else "#fb7185"
                    for row in candidates[:1]:
                        if row["Stage"]=="WAIT": continue
                        for key,label in (("CHoCH level","CHoCH"),("BOS level","BOS")):
                            if key not in row: continue
                            y=float(row[key])
                            if not math.isfinite(y): continue
                            k=(label,round(y,8))
                            if k in seen: continue
                            seen.add(k)
                            start=dates.iloc[max(0,len(dates)-35)]
                            event=row.get("Sweep UTC") if label=="Sweep" else None
                            if event:
                                start=max(dates.iloc[0],pd.to_datetime(event,utc=True))
                            fig.add_shape(type="line",x0=start,x1=dates.iloc[-1],y0=y,y1=y,line=dict(color=color,width=1,dash="dot"))
                            fig.add_annotation(x=start+(dates.iloc[-1]-start)/2,y=y,text=f"{label} {y:,.2f}",showarrow=False,yshift=8,font=dict(color=color,size=10))
                        for key in ("OB zone","FVG zone"):
                            if key not in row: continue
                            nums=re.findall(r"[0-9]+(?:\\.[0-9]+)?",str(row[key]).replace(",",""))
                            if len(nums)!=2: continue
                            lo,hi=sorted(map(float,nums))
                            k=(key,lo,hi)
                            if k in seen: continue
                            seen.add(k)
                            start=dates.iloc[max(0,len(dates)-25)]
                            fig.add_shape(type="rect",x0=start,x1=dates.iloc[-1],y0=lo,y1=hi,fillcolor=color if key=="OB zone" else "#eab308",opacity=.15,line_width=0)
                            fig.add_annotation(x=start,y=(lo+hi)/2,text=f"{key.split()[0]} {lo:,.2f}–{hi:,.2f}",showarrow=False,xanchor="left",font=dict(size=10,color=color if key=="OB zone" else "#eab308"))
                from liquidity_dashboard import pools, render_liquidity
                st.markdown("**Price action & liquidity · "+selected+"**")
                chart_options=st.columns(2)
                overlay=chart_options[0].checkbox("Show liquidity levels",value=True,key=f"liq_overlay_{asset}_{selected}")
                if overlay:
                    price=float(f.close.iloc[-1])
                    low=float(f.low.min()); high=float(f.high.max()); span=high-low
                    levels=pools(frames[selected],steps[selected],liquidity_contexts)
                    for side,color,sign in (("BSL","#b45309",1),("SSL","#0369a1",-1)):
                        chosen=[]
                        for p in sorted(levels,key=lambda p:p["distance_pct"]):
                            y=p["level"]
                            if p["side"]!=side or p["status"]!="Unswept" or sign*(y-price)<=0 or not low-.15*span<=y<=high+.15*span: continue
                            if any(abs(y-q)<.035*span for q in chosen): continue
                            chosen.append(y)
                            fig.add_shape(type="line",xref="paper",x0=.55,x1=1,y0=y,y1=y,line=dict(color=color,width=2 if len(chosen)==1 else 1,dash="dot"))
                            fig.add_annotation(xref="paper",x=.99,y=y,text=f"{side} {y:,.2f}",showarrow=False,xanchor="right",yshift=9,font=dict(color=color,size=13,family="Arial"),bgcolor="#ffffff",borderpad=3)
                            if len(chosen)>=3: break
                fig.update_layout(template="plotly_white",paper_bgcolor="#ffffff",plot_bgcolor="#ffffff",font=dict(color="#334155",size=12),height=540,xaxis_rangeslider_visible=False,margin=dict(l=16,r=105,t=42,b=48),title=dict(text=f"{asset}USD · {selected}",x=.015,font=dict(size=15,color="#131722")),xaxis=dict(tickfont=dict(color="#334155",size=12),showticklabels=True,tickformat="%b %d\n%H:%M",showline=True,linecolor="#cbd5e1",ticks="outside",tickcolor="#94a3b8",showgrid=True,gridcolor="#eef0f3",showspikes=True,spikemode="across",spikesnap="cursor",spikecolor="#87909e",spikedash="dot"),yaxis=dict(side="right",tickformat=",.2f",tickfont=dict(color="#334155",size=12),showline=True,linecolor="#cbd5e1",ticks="outside",tickcolor="#94a3b8",showticklabels=True,gridcolor="#eef0f3",showspikes=True,spikemode="across",spikesnap="cursor",spikecolor="#87909e",spikedash="dot"),showlegend=False,hovermode="closest",dragmode="pan",modebar=dict(bgcolor="#ffffff",color="#475569",activecolor="#089981"),hoverlabel=dict(bgcolor="#ffffff",font=dict(color="#131722",size=12)))
                native=chart_options[1].checkbox("TradingView chart",value=True,key=f"native_chart_{asset}_{selected}")
                last_price=float(f.close.iloc[-1])
                fig.add_hline(y=last_price,line_color="#089981",line_dash="dot",line_width=1)
                fig.add_annotation(xref="paper",x=1.005,y=last_price,text=f"{last_price:,.2f}",showarrow=False,xanchor="left",bgcolor="#089981",font=dict(color="white",size=11),borderpad=3)
                if native:
                    from tradingview_chart import render_chart
                    native_levels=[]
                    if overlay:
                        for side in ("BSL","SSL"):
                            native_levels.extend([p for p in sorted(levels,key=lambda p:p["distance_pct"]) if p["side"]==side and p["status"]=="Unswept" and (p["level"]>price if side=="BSL" else p["level"]<price)][:3])
                    from smc_strategy_registry import STRATEGIES, configuration_ids
                    chart_trades=[]
                    try:
                        chart_quote=float(spot_quote(asset))
                    except (TypeError,ValueError):
                        chart_quote=float("nan")
                    try:
                        chart_records=read_records(asset)
                    except Exception:
                        st.warning("Paper chart ledger unavailable")
                        chart_records=[]
                    for trade in chart_records:
                        if trade.get("timeframe")!=selected or trade.get("mode")!="Forward paper" or not trade.get("filled") or trade.get("status")!="PENDING": continue
                        try:
                            vals=[float(trade[k]) for k in ("entry","stop","tp2_price")]
                            if not all(math.isfinite(v) for v in vals+[chart_quote]): continue
                            if trade["side"]=="Long":
                                if not vals[1]<chart_quote<vals[2]: continue
                            elif trade["side"]=="Short":
                                if not vals[2]<chart_quote<vals[1]: continue
                            else: continue
                            after=frames[selected][frames[selected].timestamp>=int(trade["filled_at"])]
                            if len(after):
                                if trade["side"]=="Long" and (after.low.min()<=vals[1] or after.high.max()>=vals[2]): continue
                                if trade["side"]=="Short" and (after.high.max()>=vals[1] or after.low.min()<=vals[2]): continue
                            chart_trades.append(dict(id=str(trade["strategy"]).split(" ",1)[0],side=trade["side"],status=trade["status"],time=int(trade["filled_at"]),entry=vals[0],stop=vals[1],target=vals[2]))
                        except (KeyError,TypeError,ValueError): continue
                    active_ids={t["id"] for t in chart_trades}
                    chart_strategies=[dict(id=sid,name=STRATEGIES[sid.split(":")[0]][0]) for sid in sorted(configuration_ids() & active_ids)]
                    render_chart(f,native_levels,asset,selected,chart_strategies,chart_trades)
                else:
                    st.plotly_chart(fig,use_container_width=True,theme=None,config={"scrollZoom":True,"displaylogo":False,"displayModeBar":True,"modeBarButtonsToAdd":["drawline","drawrect","drawcircle","drawopenpath","drawclosedpath","eraseshape"]})
                with st.expander("Liquidity details & paper performance",expanded=False):
                    render_liquidity(frames[selected],steps[selected],liquidity_contexts,records,selected)
            except ImportError:
                st.caption("Interactive chart requires Plotly.")
    st.caption("Independent experimental entry models; strict baseline requires OB and FVG rejection with relative volume ≥1.2. Higher-timeframe alignment is not required for this experimental setup. Displayed targets use estimated fees and slippage; actual fills and futures eligibility not verified. No orders.")


# Shared alignment and execution helpers
import math
ALIGNMENT_FRAMES={"1W":604800,"1D":86400,"12H":43200,"6H":21600,"4H":14400,"1H":3600,"30M":1800,"15M":900,"5M":300,"1M":60}
def structure_bias(d):
    if len(d)<20: return "Unavailable"
    h=list(d.high); l=list(d.low)
    highs=[h[i] for i in range(2,len(h)-2) if h[i]>max(h[i-2:i]+h[i+1:i+3])]
    lows=[l[i] for i in range(2,len(l)-2) if l[i]<min(l[i-2:i]+l[i+1:i+3])]
    if min(len(highs),len(lows))<2:return "Unavailable"
    if highs[-1]>highs[-2] and lows[-1]>lows[-2]:return "Bullish"
    if highs[-1]<highs[-2] and lows[-1]<lows[-2]:return "Bearish"
    return "Mixed"
def alignment(tf,direction,biases):
    higher=[biases.get(k,"Unavailable") for k,v in ALIGNMENT_FRAMES.items() if v>ALIGNMENT_FRAMES[tf]]
    if not higher:return "Top timeframe"
    if "Unavailable" in higher:return "Incomplete HTF evidence"
    desired="Bullish" if direction=="Long" else "Bearish"
    opposite="Bearish" if direction=="Long" else "Bullish"
    if all(x==desired for x in higher):return "HTF aligned"
    if all(x==opposite for x in higher):return "Countertrend candidate"
    return "Mixed / WAIT"
def cost_target(e,s,sign):
    if not all(math.isfinite(x) for x in (e,s)) or min(e,s)<=0 or sign*(e-s)<=0:return None
    stop_fill=s*(1-sign*.0005)
    loss=sign*(e-stop_fill)+.001*(e+stop_fill)
    required=(sign*e+.001*e+2*loss)/((sign-.001)*(1-sign*.0005))
    gross=e+sign*2.3*abs(e-s)
    target=max(gross,required) if sign==1 else min(gross,required)
    return target if target>0 and math.isfinite(target) else None
