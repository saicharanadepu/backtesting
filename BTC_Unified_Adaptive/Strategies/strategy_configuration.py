import json, hashlib
from pathlib import Path
from datetime import datetime,timezone
PATH=Path(__file__).resolve().parent/"data"/"strategy_configuration.json"
FRAMES=["1M","5M","15M","30M","1H","4H","6H","12H","1D","1W"]
def load():
    return json.loads(PATH.read_text()) if PATH.exists() else {"rules":{},"history":[]}
def resolve(asset,sid,config=None):
    config=load() if config is None else config
    asset=asset.upper()
    if asset in ("BTCUSDT","ETHUSDT","SOLUSDT","ZECUSDT"): asset=asset[:-4]
    out={"enabled":True,"frames":FRAMES,"directions":["Long","Short"],"version":"default"}
    for scope in ("ALL",asset):
        out.update(config["rules"].get(scope+":"+sid,{}))
    return out
def allowed(asset,sid,tf,side,config=None):
    r=resolve(asset,sid,config)
    return r["enabled"] and tf.upper() in r["frames"] and ("Long" if side==1 else "Short") in r["directions"]
def render():
    import streamlit as st
    from smc_strategy_registry import STRATEGIES
    from altcoin_asset_intelligence import universe
    st.subheader("Strategy Configuration")
    st.caption("Global defaults and per-coin overrides. Existing trades retain their original settings.")
    config=load()
    scope=st.selectbox("Apply to",list(dict.fromkeys(["ALL","BTC","ETH","SOL","ZEC",*universe()])))
    models={**{k:v[0] for k,v in STRATEGIES.items()},"PAT01":"Historical analog breakout","PAT02":"Historical swing breakout"}
    sid=st.selectbox("Strategy",list(models),format_func=lambda k:k+" — "+models[k])
    r=resolve(scope,sid,config)
    from datetime import date,timedelta
    with st.form("strategy_editor"):
        enabled=st.checkbox("Enabled",value=r["enabled"])
        available=["15M","30M","1H","4H","1D"] if sid.startswith("PAT") else FRAMES
        frames=st.multiselect("Timeframes",available,default=[x for x in r["frames"] if x in available])
        directions=st.multiselect("Directions",["Long","Short"],default=r["directions"])
        if sid=="PAT02":
            start=st.date_input("Historical start date",date.fromisoformat(r["start"]) if r.get("start") else date.today()-timedelta(days=60))
            end=st.date_input("Historical end date",date.fromisoformat(r["end"]) if r.get("end") else date.today()-timedelta(days=30))
            similarity=st.slider("Minimum swing similarity (%)",50,100,int(r.get("similarity",80)))
            st.caption("The entire selected historical range is the reference template.")
        save=st.form_submit_button("Prepare configuration")
        run=st.form_submit_button("Run current pattern comparison") if sid=="PAT02" else False
    if sid=="PAT02" and run:
        from pattern_custom import historical_range,compare,comparable_current
        from altcoin_market_data import candles
        from pattern_workspace import FRAMES as pattern_frames
        if scope=="ALL":
            st.warning("Select an individual coin to preview its historical pattern.")
        else:
            symbol=scope if scope.endswith("USDT") else scope+"USDT"
            for tf in frames:
                if tf.lower() not in pattern_frames: continue
                try:
                    step=pattern_frames[tf.lower()]
                    ref,source=historical_range(symbol,step,start,end)
                    current=comparable_current(symbol,step,ref)
                    result=compare(ref,current,similarity)
                    from pattern_chart import render_result
                    with st.expander(tf+" · "+f"{result['score']:.1f}%"+" · "+("Confirmed" if result["confirmed"] else "WAIT"),expanded=tf=="1D" or result["confirmed"]):
                        render_result(st,tf,ref,current,result,similarity,symbol)
                except Exception as e: st.warning(tf+": "+str(e))
    if save:
        rule=dict(enabled=enabled,frames=frames,directions=directions)
        if sid=="PAT02":
            if start>end or end>=date.today():
                st.error("Select a completed historical date range.")
                return
            rule.update(start=start.isoformat(),end=end.isoformat(),similarity=similarity)
        rule["version"]=hashlib.sha256(json.dumps(rule,sort_keys=True).encode()).hexdigest()[:12]
        key=scope+":"+sid
        config["history"].append(dict(key=key,previous=config["rules"].get(key),updated_at=datetime.now(timezone.utc).isoformat(),new=rule))
        config["rules"][key]=rule
        st.session_state["strategy_config_export"]=json.dumps(config,indent=2)
    if "strategy_config_export" in st.session_state:
        st.download_button("Download configuration JSON",st.session_state["strategy_config_export"],"strategy_configuration.json",mime="application/json")
        st.info("Commit this file to data/strategy_configuration.json on main to activate it for scheduled scanners. Download alone does not activate settings.")
    st.write("Active repository configuration")
    if config["rules"]:
        st.dataframe([dict(scope=k.split(":")[0],strategy=k.split(":")[1],enabled=v.get("enabled"),timeframes=", ".join(v.get("frames",[])),version=v.get("version")) for k,v in config["rules"].items()],hide_index=True)
    else: st.caption("No saved overrides. Default settings are active.")
    st.write("Version history")
    if config["history"]:
        st.dataframe([dict(strategy=x["key"],updated=x["updated_at"],version=x["new"].get("version")) for x in config["history"][-20:]],hide_index=True)
    else: st.caption("No configuration changes recorded.")
