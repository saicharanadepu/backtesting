"""Launch from repository root: python -m streamlit run backtesting_lab/app.py --server.port 8502"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import datetime as dt
import sqlite3
import json
import pandas as pd
import streamlit as st
from backtesting_lab.historical_data import download,load,DEFAULT_DB
from backtesting_lab.context import build_context
from backtesting_lab.runner import run_batch,DEFAULT_RESULTS,MODELS,strategy_id,FRAMES

def render():
    st.markdown("""<style>
    [data-testid="stProgress"] [role="progressbar"] > div {background-color:#16a34a !important;}
    [data-testid="stProgress"] [role="progressbar"] {background-color:#dc2626 !important;accent-color:#16a34a;}
    [data-testid="stProgress"] [role="progressbar"] > div {background-color:#16a34a !important;transition:width 0.2s ease;}
    </style>""",unsafe_allow_html=True)
    class TradingProgress:
        def __init__(self,value=0.0,text=""):
            self.slot=st.empty()
            self.progress(value,text)
        def progress(self,value,text=""):
            from html import escape
            pct=max(0.0,min(100.0,float(value)*100))
            self.slot.markdown(f'<div style="font-size:14px;margin-bottom:5px">{escape(text or f"{pct:.1f}%")}</div><div role="progressbar" aria-valuenow="{pct:.1f}" aria-valuemin="0" aria-valuemax="100" style="height:8px;background:#dc2626;border-radius:6px;overflow:hidden"><div style="height:100%;width:{pct:.2f}%;background:#16a34a"></div></div>',unsafe_allow_html=True)
        def empty(self):
            self.slot.empty()
    def trading_colors(frame):
        def shade(value):
            if value in ("Pass","TP2","Target reached","Batch complete"): return "background-color:#166534;color:#ffffff"
            if value in ("Fail","SL","Error"): return "background-color:#991b1b;color:#ffffff"
            return ""
        def pnl(value):
            if pd.isna(value): return ""
            return "background-color:#166534;color:#ffffff" if value>0 else "background-color:#991b1b;color:#ffffff" if value<0 else ""
        styled=frame.style
        for name in ("Qualification","Execution","Status","status"):
            if name in frame.columns: styled=styled.map(shade,subset=[name])
        for name in ("Net R","net_r"):
            if name in frame.columns: styled=styled.map(pnl,subset=[name])
        for name,color in (("Wins","#166534"),("Pass","#166534"),("Losses","#991b1b"),("Fail","#991b1b")):
            if name in frame.columns:
                styled=styled.map(lambda v,c=color: f"background-color:{c};color:#ffffff" if pd.notna(v) and v>0 else "",subset=[name])
        return styled
    st.markdown("""<style>
    .stMainBlockContainer, .main .block-container {padding-top:1.5rem;padding-bottom:1rem;max-width:100%;}
    [data-testid="stVerticalBlock"] {gap:0.55rem;}
    [data-testid="stHorizontalBlock"] {gap:0.6rem;}
    [data-testid="stMarkdownContainer"] p {margin-bottom:0.25rem;}
    @media(max-width:700px){.stMainBlockContainer,.main .block-container{padding-left:0.65rem;padding-right:0.65rem;}}
    </style>""",unsafe_allow_html=True)
    st.title("BTC Backtesting Lab")
    st.caption("Local research only | BTC/USD | Multi-timeframe research prototype")
    st.warning("Research prototype: full historical warmup and execution validation pending. Results are not production-equivalent.")
    a,b,c,h=st.columns([1,1,0.65,1.5])
    start_date=a.date_input("Start date (UTC)",dt.date.today()-dt.timedelta(days=30))
    end_date=b.date_input("End date (exclusive, UTC)",dt.date.today())
    timeframe=c.selectbox("Timeframe",list(FRAMES))
    step=FRAMES[timeframe]
    higher=sorted((k for k in FRAMES if FRAMES[k]>step),key=lambda k:FRAMES[k])
    defaults={'1M':['5M','15M'],'5M':['15M','1H'],'15M':['1H','4H'],'30M':['1H','4H'],'1H':['4H','1D'],'4H':['12H','1D'],'6H':['1D','1W'],'12H':['1D','1W'],'1D':['1W']}
    confirmation_frames=tuple(sorted(h.multiselect('Higher-timeframe directional confirmation (experimental)',higher,default=[],key='confirm_'+timeframe),key=lambda k:FRAMES[k]))
    scope_suffix='warm-v5:'+','.join(confirmation_frames) if confirmation_frames else 'warm-v4'
    from smc_strategy_registry import STRATEGIES, configuration_ids
    configs=sorted(configuration_ids())
    st.caption("Strategy families")
    family_cols=st.columns(3)
    families=[name for col,name in zip(family_cols,["Base","RSI","Liquidity"]) if col.checkbox(name,value=True,key="bt_family_"+name)]
    eligible=[s for s in configs if ("Base" in families and ":" not in s) or ("RSI" in families and ":" in s and not s.endswith(":LIQ")) or ("Liquidity" in families and s.endswith(":LIQ"))]
    with st.expander(f"Strategies ({len(eligible)} available)",expanded=False):
        def set_strategies(value):
            for sid in eligible:
                st.session_state["bt_pick_"+sid]=value
        a,b=st.columns(2)
        a.button("Select all",on_click=set_strategies,args=(True,),key="bt_select_all")
        b.button("Clear all",on_click=set_strategies,args=(False,),key="bt_clear_all")
        models=[]
        cols=st.columns(3)
        for i,sid in enumerate(eligible):
            if cols[i%3].checkbox(sid,value=True,key="bt_pick_"+sid):
                models.append(sid)
    st.caption(f"{len(models)} of {len(eligible)} configurations selected")
    def unpack(sid):
        parts=sid.split(":")
        return STRATEGIES[parts[0]][0], parts[1] if len(parts)>1 else None, len(parts)>2
    comparison = st.checkbox("Progressive strategy comparison")
    if comparison:
        stages = st.multiselect("Comparison stages", ["Base", "RSI", "RSI + Liquidity", "RSI + Liquidity + HTF"], default=["Base", "RSI", "RSI + Liquidity", "RSI + Liquidity + HTF"])
        roots = {s.split(":")[0] for s in models}
        models = [s for s in configs if s.split(":")[0] in roots and ((s.count(":")==0 and "Base" in stages) or (s.count(":")==1 and "RSI" in stages) or (s.endswith(":LIQ") and ("RSI + Liquidity" in stages or "RSI + Liquidity + HTF" in stages)))]
        htf = confirmation_frames or tuple(k for k in defaults.get(timeframe,[]) if k in higher)
        if "RSI + Liquidity + HTF" in stages and not htf:
            st.warning("No higher confirmation timeframe available; HTF stage omitted.")
        plans = [(s, f) for s in models for f in ([()] if not s.endswith(":LIQ") else ([()] if "RSI + Liquidity" in stages else []) + ([htf] if "RSI + Liquidity + HTF" in stages and htf else []))]
    else:
        plans = [(s, confirmation_frames) for s in models]
    # BTC-only by default: never fetch peer candles without explicit opt-in.
    allow_peer=st.checkbox("Allow ETH data for DOW09 intermarket confirmation",value=False,key="bt_allow_eth_peer")
    if not allow_peer:
        skipped=sum(s.split(":")[0]=="DOW09" for s,f in plans)
        plans=[(s,f) for s,f in plans if s.split(":")[0]!="DOW09"]
        models=[s for s in models if s.split(":")[0]!="DOW09"]
        if skipped:
            st.caption(f"{skipped} DOW09 configurations skipped (BTC-only mode).")
    def scope_key(sid, frames):
        suffix = "warm-v5:"+",".join(frames) if frames else "warm-v4"
        return f"BTC:{timeframe}:{sid}:{start}:{end}:{suffix}"
    st.caption(f"{len(plans)} independent configurations | target {50*len(plans):,} resolved trades per run")
    start=int(pd.Timestamp(start_date,tz="UTC").timestamp())
    end=int(pd.Timestamp(end_date,tz="UTC").timestamp())
    offset=345600 if timeframe=="1W" else 0
    start=((start-offset+step-1)//step)*step+offset
    end=((end-offset)//step)*step+offset
    # Align to Monday UTC and include 20 complete weekly candles before the test.
    warm=((start-345600)//604800)*604800+345600-20*604800
    warm=min(warm,start-499*step)
    peer_warm=start-499*step
    st.caption(f'BTC warmup: {pd.Timestamp(warm,unit="s",tz="UTC").date()} onward; At least 20 closed weekly candles and up to 499 selected-timeframe warmup candles. First download may be large.')
    if start>=end:
        st.error("End date must be after start date.")
        st.stop()
    def cached_coverage(asset, begin):
        expected=(end-begin)//60
        if not DEFAULT_DB.exists(): return 0,expected
        with sqlite3.connect(DEFAULT_DB,timeout=30) as conn:
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='candles'").fetchone(): return 0,expected
            n=conn.execute("SELECT count(*) FROM candles WHERE asset=? AND timestamp>=? AND timestamp<?",(asset,begin,end)).fetchone()[0]
        return n,expected
    required=[("BTC",warm)]+([("ETH",peer_warm)] if any(s.startswith("DOW09") for s in models) else [])
    execution_tab, performance_tab = st.tabs(["Execution", "Performance"])
    with execution_tab:
        if st.button("Download / repair historical data"):
            p=TradingProgress(0.0,text="Historical data: 0%")
            try:
                coverage=download("BTC",warm,end,progress=lambda x:p.progress(float(x),text=f"Historical data: {float(x):.1%}"))
                st.write(coverage)
                if any(s.startswith('DOW09') for s in models):
                    st.write(download('ETH',peer_warm,end))
            except Exception as e:
                st.error(str(e))
        coverage_rows=[(asset,*cached_coverage(asset,begin)) for asset,begin in required]
        for asset,n,total in coverage_rows:
            st.caption(f"{asset} cache: {n:,}/{total:,} candles | {max(0,total-n):,} missing")
        ready=all(n==total for asset,n,total in coverage_rows)
        if not ready: st.info("Use Download / repair historical data to approve missing history before execution.")
        with st.expander("Manage downloaded candle snapshots"):
            st.caption("Delete cached historical candles only. Saved backtest results and production trading data are unaffected.")
            delete_asset=st.selectbox("Cached asset",["BTC","ETH","SOL","ZEC"],key="bt_cache_delete_asset")
            delete_scope=st.radio("Candle deletion scope",["Selected date range (including warmup)","All downloaded candles for this asset"],key="bt_cache_delete_scope")
            delete_begin=peer_warm if delete_asset=="ETH" else warm
            if delete_scope.startswith("Selected"):
                st.warning("This cache is shared across backtests. Deleting overlapping candles may require other date ranges to be repaired as well.")
            clause="asset=?" if delete_scope.startswith("All") else "asset=? AND timestamp>=? AND timestamp<?"
            params=(delete_asset,) if delete_scope.startswith("All") else (delete_asset,delete_begin,end)
            count=0
            if DEFAULT_DB.exists():
                with sqlite3.connect(DEFAULT_DB,timeout=30) as conn:
                    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='candles'").fetchone():
                        count=conn.execute("SELECT count(*) FROM candles WHERE "+clause,params).fetchone()[0]
            st.write(f"{count:,} cached candles selected for deletion")
            if not delete_scope.startswith("All"):
                st.caption(f"UTC: {pd.Timestamp(delete_begin,unit='s',tz='UTC')} to {pd.Timestamp(end,unit='s',tz='UTC')} (exclusive)")
            confirmed=st.checkbox("Confirm deletion; missing candles must be downloaded again before execution.",key=f"bt_cache_confirm_{delete_asset}_{delete_scope}_{delete_begin}_{end}_{count}")
            if st.button("Delete downloaded candles",disabled=not confirmed or count==0,key="bt_delete_candles"):
                with sqlite3.connect(DEFAULT_DB,timeout=30) as conn:
                    conn.execute("BEGIN IMMEDIATE")
                    current=conn.execute("SELECT count(*) FROM candles WHERE "+clause,params).fetchone()[0]
                    if current==0: conn.rollback()
                    if current!=count:
                        st.error("Cache changed. Review the selection again before deleting.")
                    else:
                        conn.execute("DELETE FROM candles WHERE "+clause,params)
                        conn.commit()
                        st.session_state["bt_cache_deleted_notice"]=f"Deleted {current:,} {delete_asset} candles."
                        st.rerun()
        if "bt_cache_deleted_notice" in st.session_state:
            st.success(st.session_state.pop("bt_cache_deleted_notice"))
        st.subheader("Live execution results")
        live_table=st.empty()
        live_rows=[{"Strategy":sid,"HTF":",".join(frames) or "None","Execution":"Not started","Batch resolved":0,"Wins":0,"Losses":0,"Win rate %":None,"Total resolved":0,"Qualification":"Not evaluated","Candles scanned":0,"Scan %":0.0,"Open":0,"Expired":0,"Net R":0.0,"Profit factor":None,"Error":""} for sid,frames in sorted(plans,key=lambda plan:(plan[0].split(':')[0],plan[0].count(':'),plan[0],plan[1]))]
        def hydrate_live(only_index=None):
            if not DEFAULT_RESULTS.exists():
                return
            with sqlite3.connect(DEFAULT_RESULTS,timeout=30) as conn:
                if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='state'").fetchone():
                    return
                ordered=sorted(plans,key=lambda plan:(plan[0].split(':')[0],plan[0].count(':'),plan[0],plan[1]))
                indices=range(len(ordered)) if only_index is None else (only_index,)
                for index in indices:
                    item=live_rows[index]
                    sid,frames=ordered[index]
                    saved=conn.execute("SELECT payload FROM state WHERE scope=?",(scope_key(sid,frames),)).fetchone()
                    if not saved:
                        item["Execution"]="Not started"
                        continue
                    state=json.loads(saved[0])
                    item["Candles scanned"]=max(0,(min(state["cursor"],end-step)-start)//step+1)
                    item["Scan %"]=round(100*item["Candles scanned"]/max(1,(end-start)//step),2)
                    item["Open"]=int(state["active"] is not None)
                    rows=state["trades"]
                    item["Expired"]=sum(row["status"]=="EXPIRED" for row in rows)
                    wins=sum(row["status"]=="TP2" for row in rows)
                    losses=sum(row["status"]=="SL" for row in rows)
                    n=wins+losses
                    returns=[float(row["net_r"]) for row in rows if row.get("net_r") is not None]
                    item["Net R"]=round(sum(returns),3)
                    gross_loss=sum(max(0,-v) for v in returns)
                    item["Profit factor"]=round(sum(max(0,v) for v in returns)/gross_loss,3) if gross_loss else None
                    rate=100*wins/n if n else None
                    pending=state.get("pending_batch")
                    last=pending or (state["batches"][-1] if state["batches"] else None)
                    batch_n=sum(row["status"] in ("SL","TP2") for row in rows[last["first"]:last.get("last",len(rows))]) if last else 0
                    item.update({"Execution":"Target reached" if n>=500 else "History exhausted" if state["cursor"]>=end-step else "Checkpoint saved" if pending else "Ready for next batch","Batch resolved":batch_n,"Wins":wins,"Losses":losses,"Win rate %":round(rate,2) if rate is not None else None,"Total resolved":n,"Qualification":("Pass" if rate>=20 else "Fail") if n>=500 else "Insufficient sample"})
        try:
            hydrate_live()
        except (sqlite3.Error,ValueError,KeyError) as exc:
            st.warning(f"Could not load saved execution results: {exc}")
        def show_live():
            live_table.dataframe(trading_colors(pd.DataFrame(live_rows)),hide_index=True,use_container_width=True,height=min(420, 38+35*max(1,len(live_rows))))
        show_live()
        import threading
        from concurrent.futures import ThreadPoolExecutor, as_completed
        @st.cache_resource
        def background_backtest_job():
            return {"lock":threading.Lock(),"thread":None,"states":{},"error":"","scope":None,"cancel":threading.Event()}
        job=background_backtest_job()
        worker_count=st.selectbox("Parallel strategy workers",[1,2,3,4],index=1,key="bt_workers")
        execution_order=sorted(plans,key=lambda plan:(plan[0].split(':')[0],plan[0].count(':'),plan[0],plan[1]))
        job_scope=tuple(scope_key(sid,frames) for sid,frames in execution_order)
        def background_run():
            try:
                data=load("BTC",warm,end)
                if job["cancel"].is_set():
                    with job["lock"]:
                        job["states"]={i:("Stopped (no work started)","") for i in range(len(execution_order))}
                    return
                context=build_context(data)
                if job["cancel"].is_set():
                    with job["lock"]:
                        job["states"]={i:("Stopped (checkpoint preserved)","") for i in range(len(execution_order))}
                    return
                peer=load("ETH",peer_warm,end) if any(s.startswith("DOW09") for s in models) else None
                from collections import OrderedDict
                class BoundedSignals(OrderedDict):
                    def __setitem__(self,key,value):
                        super().__setitem__(key,value)
                        if len(self)>100000: self.popitem(last=False)
                def execute(i,sid,frames):
                    with job["lock"]: job["states"][i]=("Running","")
                    model,variant,liquidity=unpack(sid)
                    return run_batch(data,model,start=start,end=end,limit=50,variant=variant,liquidity=liquidity,prepared_context=context,peer=peer if sid.startswith("DOW09") else None,signal_cache=BoundedSignals(),timeframe=timeframe,confirmation_frames=frames,cancel_event=job["cancel"])
                with ThreadPoolExecutor(max_workers=int(worker_count)) as pool:
                    futures={pool.submit(execute,i,sid,frames):i for i,(sid,frames) in enumerate(execution_order)}
                    for future in as_completed(futures):
                        i=futures[future]
                        try:
                            result=future.result()
                            status="Stopped (checkpoint saved)" if result.get("cancelled") else "Target reached" if result.get("target_reached") else "History exhausted" if result["exhausted"] else "Batch complete"
                            outcome=(status,"")
                        except Exception as exc: outcome=("Error",str(exc))
                        with job["lock"]: job["states"][i]=outcome
            except Exception as exc:
                with job["lock"]: job["error"]=str(exc)
        @st.fragment(run_every=3)
        def execution_controls():
            with job["lock"]:
                running=job["thread"] is not None and job["thread"].is_alive()
            run_col,stop_col=st.columns([1,1])
            if run_col.button("Run next 50 orders",type="primary",disabled=not plans or not ready or running):
                with job["lock"]:
                    if job["thread"] is None or not job["thread"].is_alive():
                        job["cancel"].clear()
                        job.update(scope=job_scope,states={i:("Queued","") for i in range(len(plans))},error="")
                        job["thread"]=threading.Thread(target=background_run,daemon=True,name="backtesting-job")
                        job["thread"].start()
            if stop_col.button("Stop execution",disabled=not running):
                job["cancel"].set()
                st.warning("Stop requested. Workers will save their current checkpoints and stop.")
            with job["lock"]:
                running=job["thread"] is not None and job["thread"].is_alive()
                states=dict(job["states"]) if job["scope"]==job_scope else {}
                error=job["error"] if job["scope"]==job_scope else ""
            hydrate_live()
            for i,(status,err) in states.items():
                if status in ("Queued","Running") and not running: continue
                live_rows[i].update({"Execution":status,"Error":err})
            st.dataframe(trading_colors(pd.DataFrame(live_rows)),hide_index=True,use_container_width=True,height=min(420,38+35*max(1,len(live_rows))))
            if running: st.info("Background backtest running. Refreshing or navigating away does not cancel the job while this server process stays alive.")
            if error: st.error(error)
            if states:
                finished=sum(status not in ("Queued","Running") for status,_ in states.values())
                st.progress(finished/max(1,len(states)),text=f"Configurations completed: {finished}/{len(states)}")
        live_table.empty()
        execution_controls()
    with performance_tab:
        def metrics(rows):
            wins=sum(r["status"]=="TP2" for r in rows)
            losses=sum(r["status"]=="SL" for r in rows)
            n=wins+losses
            returns=[float(r["net_r"]) for r in rows if r.get("net_r") is not None]
            equity=pd.Series([0.0]+returns).cumsum()
            gross_win=sum(max(0,r) for r in returns)
            gross_loss=sum(max(0,-r) for r in returns)
            return {"Resolved":n,"Pass":wins,"Fail":losses,"Win rate %":round(100*wins/n,2) if n else None,"Expired":sum(r["status"]=="EXPIRED" for r in rows),"Net R":round(sum(returns),3),"Profit factor":round(gross_win/gross_loss,3) if gross_loss else None,"Max drawdown R":round(float((equity.cummax()-equity).max()),3)}
        latest=[]; cumulative=[]; trades=[]; curves=[]
        if DEFAULT_RESULTS.exists():
            with sqlite3.connect(DEFAULT_RESULTS) as conn:
                for sid,frames in plans:
                    key=scope_key(sid,frames)
                    row=conn.execute("SELECT payload FROM state WHERE scope=?",(key,)).fetchone()
                    if not row: continue
                    state=json.loads(row[0])
                    rows=state["trades"]
                    batches=state["batches"]
                    m=metrics(rows)
                    cumulative.append({"Strategy":sid,"HTF":",".join(frames) or "None","Status":"Target reached" if m["Resolved"]>=500 else "History exhausted" if state["cursor"]>=end-step else "In progress","Progress":f"{m['Resolved']}/500","Batches":len(batches),"Open":int(state["active"] is not None),**m})
                    if batches:
                        last=batches[-1]
                        latest.append({"Strategy":sid,"HTF":",".join(frames) or "None",**metrics(rows[last["first"]:last["last"]])})
                    trades.extend(dict(row, Comparison=sid+" | "+(",".join(frames) or "No HTF")) for row in rows)
                    equity=0.0
                    for index, trade in enumerate(rows,1):
                        if trade.get("net_r") is not None:
                            equity+=float(trade["net_r"])
                            curves.append({"Trade":index,"Equity R":equity,"Comparison":sid+" | "+(",".join(frames) or "No HTF")})
        if cumulative:
            import plotly.express as px
            totals=pd.DataFrame(cumulative)
            a,b,c=st.columns(3)
            a.metric("Resolved trades",int(totals["Resolved"].sum()))
            b.metric("Wins",int(totals["Pass"].sum()))
            c.metric("Losses",int(totals["Fail"].sum()))
            if totals["Resolved"].sum():
                st.plotly_chart(px.pie(names=["Wins","Losses"],values=[totals["Pass"].sum(),totals["Fail"].sum()],title="Resolved outcomes",color=["Wins","Losses"],color_discrete_map={"Wins":"#16a34a","Losses":"#dc2626"}),use_container_width=True)
            if curves:
                st.plotly_chart(px.line(pd.DataFrame(curves),x="Trade",y="Equity R",color="Comparison",title="Cumulative net R by configuration"),use_container_width=True)
        for title,records in [("Latest batch",latest),("Cumulative leaderboard",cumulative),("Trade history",trades)]:
            st.subheader(title)
            if records:
                frame=pd.DataFrame(records)
                if title=="Cumulative leaderboard":
                    a,b,c=st.columns(3)
                    minimum=a.number_input("Minimum resolved trades",min_value=0,max_value=500,value=0,step=50)
                    threshold=b.number_input("Minimum win rate %",min_value=0.0,max_value=100.0,value=20.0,step=5.0)
                    profitable=c.checkbox("Positive net R only")
                    st.caption("Qualification filters are research screens, not proof of profitability. Unfiltered execution data remains saved.")
                    frame=frame[(frame["Resolved"]>=minimum)&(pd.to_numeric(frame["Win rate %"],errors="coerce").fillna(-1)>=threshold)]
                    if profitable: frame=frame[frame["Net R"]>0]
                    frame=frame.sort_values(["Net R","Win rate %","Resolved"],ascending=False,na_position="last").reset_index(drop=True)
                    frame.insert(0,"Rank",range(1,len(frame)+1))
                display_frame=frame
                if title=="Trade history":
                    page_size=250
                    page_count=max(1,(len(frame)+page_size-1)//page_size)
                    page=st.number_input("Trade history page",min_value=1,max_value=page_count,value=1,step=1,key="bt_trade_page")
                    display_frame=frame.iloc[(page-1)*page_size:page*page_size]
                    st.caption(f"Page {page}/{page_count} | {len(frame):,} total records | CSV contains all records")
                st.dataframe(trading_colors(display_frame),use_container_width=True,hide_index=True,height=min(480,38+35*max(1,len(display_frame))))
                st.download_button("Download CSV",frame.to_csv(index=False),file_name=title.lower().replace(" ","_")+".csv",key=title)
            else: st.info("No results yet.")

        st.subheader("Expandable strategy report")
        if cumulative:
            totals=pd.DataFrame(cumulative)
            st.caption(f"{timeframe} | {len(totals)} saved configurations | {int(totals.Resolved.sum()):,} resolved trades")
            with st.expander(f"{timeframe} — strategy summary",expanded=True):
                ranked=totals.sort_values(["Net R","Max drawdown R","Resolved"],ascending=[False,True,False])
                st.dataframe(trading_colors(ranked),hide_index=True,use_container_width=True)
            # Render trade details only for the selected configuration, not every collapsed panel.
            options={(item["Strategy"],item["HTF"]):item for item in ranked.to_dict("records")}
            selected=st.selectbox("Inspect strategy trades",list(options),format_func=lambda key:f"{key[0]} | {key[1]}",key="bt_inspect_strategy")
            item=options[selected]
            with st.expander(f"{timeframe} / {selected[0]} — {item['Resolved']} trades | {item['Pass']}W / {item['Fail']}L | {item['Net R']:+.3f} R",expanded=True):
                st.dataframe(trading_colors(pd.DataFrame([item])),hide_index=True,use_container_width=True)
                comparison_key=selected[0]+" | "+("No HTF" if selected[1]=="None" else selected[1])
                records=[row for row in trades if row["Comparison"]==comparison_key]
                if records: st.dataframe(trading_colors(pd.DataFrame(records)),hide_index=True,use_container_width=True)
                else: st.caption("No closed trade records.")
        else: st.info("Run a strategy to populate the report.")
        st.subheader("Execution Data Management")
        st.caption("Manage local backtest results only. Historical candle cache and production data are not affected.")
        if DEFAULT_RESULTS.exists():
            import io
            import zipfile
            scope_choice=st.radio("Execution data scope",["Selected strategies and dates","All local execution results"],key="cleanup_scope")
            selected_keys={scope_key(sid,frames) for sid,frames in plans}
            with sqlite3.connect(DEFAULT_RESULTS,timeout=30) as conn:
                stored=conn.execute("SELECT scope,payload FROM state ORDER BY scope").fetchall()
            snapshot={key:payload for key,payload in stored if scope_choice=="All local execution results" or key in selected_keys}
            states={key:json.loads(payload) for key,payload in snapshot.items()}
            st.write(f"{len(states)} saved strategy executions | {sum(len(v['trades']) for v in states.values()):,} closed records")
            st.caption(f"Results database: {DEFAULT_RESULTS.stat().st_size/1048576:.2f} MB")
            if states:
                archive=io.BytesIO()
                summaries=[]; batch_rows=[]; trade_rows=[]
                for key,state in states.items():
                    summaries.append({"Scope":key,"Cursor":state["cursor"],"Open":int(state["active"] is not None),**metrics(state["trades"])})
                    for i,batch in enumerate(state["batches"],1):
                        batch_rows.append({"Scope":key,"Batch":i,**batch,**metrics(state["trades"][batch["first"]:batch["last"]])})
                    trade_rows.extend({"Scope":key,**row} for row in state["trades"])
                with zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_DEFLATED) as z:
                    z.writestr("execution_snapshot.json",json.dumps(states,indent=2))
                    for name,rows in [("summary",summaries),("batches",batch_rows),("trades",trade_rows)]:
                        z.writestr(name+".csv",pd.DataFrame(rows).to_csv(index=False))
                st.download_button("Export execution data (ZIP)",archive.getvalue(),file_name="btc_backtest_execution.zip",mime="application/zip")
                st.warning("Deleting results also deletes their checkpoints and open simulated trades. Future runs restart from the selected start date. Export first if you need the records.")
                import hashlib
                fingerprint=hashlib.sha256(json.dumps([scope_choice,sorted(snapshot.items())],separators=(",",":")).encode()).hexdigest()
                previous=st.session_state.get("cleanup_fingerprint")
                if previous!=fingerprint:
                    st.session_state["cleanup_confirm"]=False
                    st.session_state["cleanup_fingerprint"]=fingerprint
                confirmed=st.checkbox("I confirm permanent deletion of the displayed execution data",key="cleanup_confirm")
                if st.button("Delete execution data",disabled=not confirmed):
                    try:
                        with sqlite3.connect(DEFAULT_RESULTS,timeout=30) as conn:
                            conn.execute("BEGIN IMMEDIATE")
                            for key,payload in snapshot.items():
                                current=conn.execute("SELECT payload FROM state WHERE scope=?",(key,)).fetchone()
                                if current is None or current[0]!=payload:
                                    raise RuntimeError("Execution data changed; refresh and review before deleting.")
                            conn.executemany("DELETE FROM state WHERE scope=?",[(key,) for key in snapshot])
                        try:
                            with sqlite3.connect(DEFAULT_RESULTS,timeout=30,isolation_level=None) as conn:
                                conn.execute("VACUUM")
                            st.session_state["cleanup_notice"]="Execution data deleted and database compacted."
                        except sqlite3.Error as e:
                            st.session_state["cleanup_notice"]="Execution data deleted; compaction failed: "+str(e)
                        st.session_state.pop("cleanup_fingerprint",None)
                        st.rerun()
                    except Exception as e:
                        st.error(str(e))
            else:
                st.info("No saved executions in this scope.")
        else:
            st.info("No execution database yet.")
        if "cleanup_notice" in st.session_state:
            st.info(st.session_state.pop("cleanup_notice"))

if __name__ == '__main__':
    st.set_page_config(page_title='BTC Backtesting Lab',layout='wide')
    render()
