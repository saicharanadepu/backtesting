"""
Crypto Strategy Backtesting Studio — local Windows launcher.
Run from a terminal: streamlit run crypto_strategy_backtesting_studio.py

Choose the candle folder and strategy-code folder inside the UI.
The strategy folder must contain the existing project modules, including:
smc_strategy_registry.py, smc_monitor.py, btc_reversal.py, adaptive_smc_rsi.py,
liquidity_exits.py, and backtesting_lab/runner.py + context.py.
"""
from __future__ import annotations

import importlib
import concurrent.futures as cf
import multiprocessing as mp
import tempfile
import queue
import threading
import hashlib
import time
import uuid
import inspect
import json
import os
import re
import sqlite3
import zipfile
import sys
from pathlib import Path
from datetime import date, timedelta

from local_candle_cache import load_cached
from results_dashboard import dashboard, save_report

import pandas as pd
import streamlit as st



def choose_folder(key: str, title: str) -> str:
    """Open a native Windows folder picker on the machine running Streamlit."""
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        selected = filedialog.askdirectory(title=title, mustexist=True)
        root.destroy()
        if selected:
            st.session_state[key] = selected
        return selected or st.session_state.get(key, "")
    except Exception as exc:
        st.warning(f"Native folder picker unavailable ({exc}). Paste the path in the field instead.")
        return st.session_state.get(key, "")

def find_strategy_root(folder: Path):
    """Find a complete strategy repository under the selected folder."""
    if not folder or not folder.is_dir():
        return None
    candidates = [folder]
    try:
        candidates.extend(
            d for d in folder.rglob("*")
            if d.is_dir() and (d / "smc_strategy_registry.py").is_file()
        )
    except OSError:
        pass
    for root in candidates:
        required = [
            root / "smc_strategy_registry.py",
            root / "smc_monitor.py",
            root / "btc_reversal.py",
            root / "adaptive_smc_rsi.py",
            root / "liquidity_exits.py",
            root / "backtesting_lab" / "runner.py",
            root / "backtesting_lab" / "context.py",
        ]
        if all(x.is_file() for x in required):
            return root
    return None

def discover_candles(folder: Path):
    exts = {".csv", ".parquet", ".pq", ".zip"}
    return sorted([x for x in folder.rglob("*") if x.is_file() and x.suffix.lower() in exts])

def normalize_candles(path: Path) -> pd.DataFrame:
    """Read Binance public-data ZIP/CSV or Parquet candles, with or without CSV headers."""
    if path.suffix.lower() in {".parquet", ".pq"}:
        d = pd.read_parquet(path)
    elif path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as archive:
            members = [n for n in archive.namelist() if n.lower().endswith(".csv")]
            if not members:
                raise ValueError(f"{path.name}: ZIP contains no CSV file")
            with archive.open(members[0]) as stream:
                d = pd.read_csv(stream, header=None, dtype=str)
    else:
        # Read as strings first so mixed header/data rows don't force object parsing.
        d = pd.read_csv(path, header=None, dtype=str)

    # Binance kline CSV layout (12 fields); some downloaded archives include a header row,
    # while the official public-data archives are commonly headerless.
    binance_cols = [
        "open_time", "open", "high", "low", "close", "volume", "close_time",
        "quote_asset_volume", "number_of_trades", "taker_buy_base_asset_volume",
        "taker_buy_quote_asset_volume", "ignore"
    ]
    if all(isinstance(c, int) for c in d.columns):
        if len(d.columns) > len(binance_cols):
            raise ValueError(f"{path.name}: unexpected {len(d.columns)}-column candle file")
        d.columns = binance_cols[:len(d.columns)]
        first_ts = str(d.iloc[0, 0]).strip().lower() if len(d) else ""
        if first_ts in {"open_time", "timestamp", "time", "datetime", "date"}:
            d = d.iloc[1:].copy()
    else:
        d.columns = [str(c).strip().lower() for c in d.columns]

    aliases = {
        "time": "timestamp", "datetime": "timestamp", "date": "timestamp",
        "open_time": "timestamp", "vol": "volume"
    }
    d = d.rename(columns={k: v for k, v in aliases.items()
                          if k in d.columns and v not in d.columns})
    required = ["timestamp", "open", "high", "low", "close", "volume"]
    missing = [c for c in required if c not in d.columns]
    if missing:
        raise ValueError(f"{path.name}: missing required OHLCV columns {missing}")

    # Parse numeric Binance timestamps explicitly (ms or seconds). Avoid pandas
    # interpreting a numeric string as a calendar date or nanoseconds.
    raw_ts = d["timestamp"].astype(str).str.strip()
    numeric_ts = pd.to_numeric(raw_ts, errors="coerce")
    numeric_share = float(numeric_ts.notna().mean()) if len(numeric_ts) else 0.0
    if numeric_share >= 0.95:
        good = numeric_ts.dropna()
        if good.empty:
            raise ValueError(f"{path.name}: no numeric timestamps found")
        median_value = float(good.median())
        if median_value > 10**14:
            unit = "us"
        elif median_value > 10**11:
            unit = "ms"
        elif median_value > 10**8:
            unit = "s"
        else:
            raise ValueError(f"{path.name}: timestamp magnitude is not a recognized Unix epoch")
        parsed_ts = pd.to_datetime(numeric_ts, unit=unit, utc=True, errors="coerce")
    else:
        parsed_ts = pd.to_datetime(raw_ts, utc=True, errors="coerce")

    invalid_ts = parsed_ts.isna()
    if invalid_ts.any():
        examples = raw_ts[invalid_ts].head(5).tolist()
        raise ValueError(
            f"{path.name}: {int(invalid_ts.sum())} invalid timestamps after header detection; "
            f"examples: {examples}"
        )

    d["timestamp"] = parsed_ts.dt.as_unit("s").astype("int64")
    for c in required[1:]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d = d[required].dropna().sort_values("timestamp").drop_duplicates("timestamp").reset_index(drop=True)
    if d.empty:
        raise ValueError(f"{path.name}: no valid OHLCV rows")

    valid = (
        (d.low > 0)
        & (d.low <= d[["open", "close"]].min(axis=1))
        & (d.high >= d[["open", "close"]].max(axis=1))
        & (d.high >= d.low)
        & (d.volume >= 0)
    )
    if not valid.all():
        raise ValueError(f"{path.name}: invalid OHLCV rows found ({int((~valid).sum())})")
    return d

def running_report():
    st.subheader("Running trade report")
    root=Path.home()/".btc_backtesting"
    folders=sorted((root/"backend_runs").glob("*/run.json"),key=lambda p:p.stat().st_mtime,reverse=True)
    if not folders:
        st.info("Start a backtest to see its live trades.")
        return
    ids=[p.parent.name for p in folders]
    run=st.selectbox("Execution",ids,key="live_run_selector",format_func=lambda k:k[:12])
    @st.fragment(run_every="3s")
    def refresh():
        path=root/"reports"/(run+".json")
        if not path.exists():
            st.info("Waiting for backend report.")
            return
        try:
            obj=json.loads(path.read_text(encoding="utf-8"))
        except (OSError,ValueError):
            st.info("Waiting for next report snapshot.")
            return
        st.caption("Execution status: "+str(obj.get("meta",{}).get("Status","Unknown")))
        trades=pd.DataFrame(obj.get("trades",[]))
        if trades.empty:
            st.info("Waiting for first recorded trade.")
            return
        trades["Direction"]=trades.get("side",pd.Series(index=trades.index,dtype=str)).replace({"Long":"BUY","Short":"SELL"})
        trades["Signal UTC"]=pd.to_datetime(trades.get("signal_close",pd.Series(index=trades.index,dtype=float)),unit="s",utc=True,errors="coerce")
        for key,label in [("reference_entry","Entry (reference)"),("stop","SL"),("tp2_price","TP"),("entry_reason","Why trade"),("status","Outcome"),("net_r","Net R")]:
            trades[label]=trades.get(key,pd.Series(index=trades.index,dtype=object))
        cols=["Configuration","Direction","Signal UTC","Entry (reference)","SL","TP","Why trade","Outcome","Net R"]
        st.caption(f"{len(trades):,} recorded trades · refresh every 3 seconds · latest recorded rows first")
        st.dataframe(trades.iloc[::-1][[c for c in cols if c in trades]].head(1000),hide_index=True,width="stretch",height=520)
        st.download_button("Download all recorded trades",trades.to_csv(index=False),"running_trades.csv","text/csv",key="live_trade_csv")
    refresh()

def main():
    st.set_page_config(page_title="Crypto Strategy Backtesting Studio", layout="wide")
    st.title("Crypto Strategy Backtesting Studio")
    st.caption("LOCAL v7 | Persistent strategy registry | In-page threads")
    st.caption("Local historical research • no production ledger writes • closed-candle execution")

    page = st.radio("Workspace", ["Run backtest", "Results dashboard", "BTC Notes"], horizontal=True, label_visibility="collapsed", key="workspace_navigation")
    st.divider()
    if page == "BTC Notes":
        from btc_notes_ui import render
        render(normalize_candles)
        return
    if page == "Running report":
        running_report()
        return
    if page == "Results dashboard":
        dashboard()
        return
    st.subheader("1. Select local BTC data")
    repo_root = Path(__file__).resolve().parent
    settings = Path.home() / ".btc_backtesting" / "settings.json"
    if "candle_dir" not in st.session_state:
        try: st.session_state.candle_dir = json.loads(settings.read_text())["data"]
        except (OSError, ValueError, KeyError): st.session_state.candle_dir = str(repo_root / "data")
    if "strategy_dir" not in st.session_state:
        st.session_state.strategy_dir = str(repo_root / "Strategies")
    upload_root = settings.parent / "uploaded_candles"
    saved_uploads = discover_candles(upload_root) if upload_root.is_dir() else []
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Historical candles**")
        mode = st.radio("Data source", ["Saved uploads", "Upload from computer", "Server/local path"], index=0 if saved_uploads else 1, horizontal=True)
        uploaded = []
        if mode == "Upload from computer":
            st.caption("Select BTC ZIP, CSV or Parquet files. Data is transferred to this Streamlit server, not GitHub. Cloud storage is temporary.")
            uploaded = st.file_uploader("Upload BTC historical data", type=["zip","csv","parquet","pq"], accept_multiple_files=True)
            candle_dir = ""
        elif mode == "Saved uploads":
            st.caption(f"{len(saved_uploads)} saved historical files available on this server.")
            candle_dir = ""
        else:
            if sys.platform == "win32" and st.button("Browse candle folder"):
                choose_folder("candle_dir", "Select candle folder")
            candle_dir = st.text_input("Candle file or folder path", key="candle_dir")
    with c2:
        st.markdown("**Strategy Python files**")
        strategy_dir = st.text_input("Strategy-code folder path", key="strategy_dir")
    source = Path(candle_dir).expanduser() if candle_dir else None
    candle_files = ([source] if source.is_file() else discover_candles(source) if source.is_dir() else []) if source else []
    if mode == "Saved uploads":
        options = {str(p.relative_to(upload_root)): p for p in saved_uploads}
        selected = st.multiselect("Saved candle files", list(options), default=list(options), format_func=lambda k: options[k].name+" · "+k.split("/")[0][:8])
        candle_files = [options[k] for k in selected]
    if uploaded:
        upload_root.mkdir(parents=True, exist_ok=True)
        for item in uploaded:
            buf = item.getbuffer()
            digest = hashlib.sha256(buf).hexdigest()
            folder = upload_root / digest
            folder.mkdir(exist_ok=True)
            target = folder / Path(item.name).name
            if not target.exists():
                with tempfile.NamedTemporaryFile(dir=folder, delete=False) as f:
                    temp_path = Path(f.name)
                    f.write(buf)
                try:
                    os.replace(temp_path, target)
                finally:
                    temp_path.unlink(missing_ok=True)
            candle_files.append(target)
        st.success(f"{len(candle_files)} uploaded files saved for future sessions.")
    elif candle_files and source:
        settings.parent.mkdir(parents=True, exist_ok=True)
        settings.write_text(json.dumps({"data":str(source.resolve())}))
    rebuild_cache = st.checkbox("Rebuild local candle cache", value=False)
    selected_strategy_folder = Path(strategy_dir) if strategy_dir else None
    strategy_root = find_strategy_root(selected_strategy_folder) if selected_strategy_folder else None
    required_modules = ["smc_strategy_registry.py", "smc_monitor.py", "btc_reversal.py",
                        "adaptive_smc_rsi.py", "liquidity_exits.py",
                        "backtesting_lab/runner.py", "backtesting_lab/context.py"]
    missing_modules = [name for name in required_modules
                       if not strategy_root or not (strategy_root / name).is_file()]

    st.write(f"**Candle files found:** {len(candle_files)}")
    if candle_files:
        st.caption("Example files: " + ", ".join(x.name for x in candle_files[:8]))
        if any(x.suffix.lower() == ".zip" for x in candle_files):
            st.caption("Binance ZIP archives are supported; select a ZIP containing a kline CSV. For monthly data, select the relevant month archive or concatenate months before testing.")
    if missing_modules:
        st.error("Strategy engine is incomplete. Missing required files: " + ", ".join(missing_modules))
        st.caption("The earlier green status was incorrect: the app had not checked that backtesting_lab/runner.py existed. Select the repository root containing both smc_monitor.py and backtesting_lab/runner.py.")
    else:
        st.success("Strategy engine files detected.")
        st.caption(f"Resolved strategy project root: {strategy_root}")

    st.subheader("2. Choose candle history and test settings")
    if not candle_files:
        st.info("Upload BTC data or select a path accessible to the Streamlit server.")
        return

    # Binance daily archives are named like BTCUSDT-1m-2020-01-01.zip.
    dated_files = {}
    for file_path in candle_files:
        match = re.search(r"(20\d{2}-\d{2}-\d{2})", file_path.name)
        if match:
            try:
                dated_files.setdefault(date.fromisoformat(match.group(1)), []).append(file_path)
            except ValueError:
                pass

    # Inspect actual candle coverage, including bundled and mixed archives.
    selected_files = candle_files
    @st.cache_data(show_spinner="Inspecting BTC historical coverage…", max_entries=4)
    def inspect_coverage(file_keys):
        frame = load_cached([Path(k[0]) for k in file_keys], normalize_candles,
                            Path.home() / ".btc_backtesting" / "candles")
        if frame.empty: raise ValueError("No valid BTC candles")
        return int(frame.timestamp.iloc[0]), int(frame.timestamp.iloc[-1]), int((frame.timestamp.diff()>60).sum())
    try:
        keys = tuple((str(p),p.stat().st_size,p.stat().st_mtime_ns) for p in selected_files)
        coverage_dir = settings.parent / "coverage"
        coverage_dir.mkdir(parents=True, exist_ok=True)
        coverage_key = hashlib.sha256(repr(("coverage-v1", keys)).encode()).hexdigest()
        coverage_file = coverage_dir / (coverage_key + ".json")
        cached = None
        if not rebuild_cache:
            try:
                cached = json.loads(coverage_file.read_text())
                if not isinstance(cached, list) or len(cached) != 3 or not all(isinstance(v, int) for v in cached): cached = None
            except (OSError, ValueError): pass
        if cached is None:
            first,last,gaps = inspect_coverage(keys)
            with tempfile.NamedTemporaryFile(mode="w", dir=coverage_dir, delete=False) as f:
                temp_path = Path(f.name)
                json.dump([first,last,gaps], f)
            try:
                os.replace(temp_path, coverage_file)
            finally:
                temp_path.unlink(missing_ok=True)
        else:
            first,last,gaps = cached
            st.caption("Historical coverage restored from disk cache.")
    except Exception as exc:
        st.error(f"Unable to inspect candle coverage: {exc}")
        return
    first_day = pd.to_datetime(first,unit="s",utc=True).ceil("D").date()
    last_day = (pd.to_datetime(last+60,unit="s",utc=True).floor("D")-pd.Timedelta(days=1)).date()
    earliest = first_day + timedelta(days=180)
    if earliest > last_day:
        st.error("Insufficient history for 180-day full-registry warmup.")
        return
    st.caption(f"Available complete-day bounds: {first_day} to {last_day}. Detected gaps: {gaps}.")
    d1,d2 = st.columns(2)
    widget_key = hashlib.sha256(repr(keys).encode()).hexdigest()[:16]
    start_date = d1.date_input("Start date (UTC)", value=earliest,min_value=earliest,max_value=last_day,key="start_"+widget_key)
    end_date = d2.date_input("End date (UTC, inclusive)",value=last_day,min_value=earliest,max_value=last_day,key="end_"+widget_key)
    st.caption("180 days of preceding warmup are included automatically. Gaps outside the selected window do not block execution.")
    if start_date > end_date:
        st.error("Start date must be on or before end date.")
        return

    # Do not read thousands of ZIP archives during page rendering.
    # Infer source interval from Binance filenames; load and validate the actual
    # candle data only after the user presses Run Backtest.
    sample_names = " ".join(fp.name.lower() for fp in selected_files[:20])
    if re.search(r"(^|[-_])1m([-_.]|$)", sample_names):
        common_step = 60
        inferred = "1M"
    elif re.search(r"(^|[-_])5m([-_.]|$)", sample_names):
        common_step = 300
        inferred = "5M"
    else:
        common_step = 60
        inferred = "1M (assumed; verified when run)"

    st.info(
        f"Selected {len(selected_files):,} archive(s) for {start_date} through {end_date}. "
        "The selected test and warmup window will be validated when you click Run Backtest."
    )

    c = st.columns(3)[2]
    entry_tf = c.selectbox("Entry timeframe", ["1M","5M","15M","30M","1H","4H","1D"], index=1 if common_step <= 300 else 0)
    family = st.selectbox("Strategy family", ["All", "SMC", "DOW", "PA"])
    run_mode = st.selectbox("Run mode", ["All selected configurations", "One configuration first"])


    frame_seconds = {"1M":60, "5M":300, "15M":900, "30M":1800,
                     "1H":3600, "4H":14400, "6H":21600, "12H":43200,
                     "1D":86400, "1W":604800}
    htf_enabled = st.checkbox("Enable higher-timeframe (HTF) confirmation", value=False)
    htf_choices = [name for name, seconds in frame_seconds.items()
                   if seconds > frame_seconds[entry_tf]]
    confirmation_frames = []
    if htf_enabled:
        default_htfs = [x for x in ["1H", "4H"] if x in htf_choices][:1]
        confirmation_frames = st.multiselect(
            "HTF confirmation timeframe(s)", htf_choices, default=default_htfs,
            help="Only fully closed HTF candles are used. Signals must align with every selected HTF."
        )
        if not confirmation_frames:
            st.warning("HTF is enabled but no higher timeframe is selected. Choose at least one HTF.")
    st.caption("Entry timeframe: " + entry_tf + " | HTF confirmation: " +
               (", ".join(confirmation_frames) if htf_enabled and confirmation_frames else
                ("Enabled — not configured" if htf_enabled else "Off")))
    if missing_modules:
        st.info("Select the folder containing the complete existing strategy project before execution.")
        return

    # Import actual strategy modules from the selected local project folder.
    root_str = str(strategy_root.resolve())
    if root_str not in sys.path:
        sys.path.insert(0, root_str)
    try:
        importlib.invalidate_caches()
        from smc_strategy_registry import STRATEGIES, configuration_ids
        from local_direction_runner import run_batch, DEFAULT_RESULTS, FRAMES, strategy_id, compatible_detect
        st.caption("Runner source: " + str(sys.modules['local_direction_runner'].__file__))
        from backtesting_lab.context import build_context
        if "progress" not in inspect.signature(run_batch).parameters:
            st.error(
                "The selected backtesting_lab/runner.py is an older version and does not expose "
                "the progress callback. Update that runner from the local-backtesting-1m project "
                "before using live scan progress."
            )
            return
        from local_price_action import MODELS as PA_MODELS
        all_ids = sorted(set(configuration_ids()) | set(PA_MODELS))
        st.caption(f"Strategy registry: {len(all_ids)} total configurations · {len(STRATEGIES)} base strategies")
        st.caption(f"Registry source: {sys.modules['smc_strategy_registry'].__file__}")
        baseline_ids = set(configuration_ids())
        expected_btc = {sid for sid in STRATEGIES if sid != "DOW09"}
        present_btc = {sid.split(":")[0] for sid in baseline_ids}
        counts_ok = all(sum(x.split(":")[0] == sid for x in baseline_ids) == 11 for sid in expected_btc)
        if len(baseline_ids) == 297 and present_btc == expected_btc and len(expected_btc) == 27 and counts_ok:
            st.info("BTC-only registry: 297 configurations. DOW09 (11 configurations requiring ETH history) is excluded.")
        elif family != "PA" and len(baseline_ids) < 308:
            st.warning(f"Registry coverage: {len(baseline_ids)}/308 baseline configurations. Missing configurations are not included.")
        ids = [sid for sid in all_ids if family == "All" or sid.startswith(family)]
    except Exception as exc:
        st.error(f"Could not import the selected strategy project: {exc}")
        return

    select_all = st.checkbox(f"Select all {len(ids)} available configurations", value=True)
    selected_ids = ids if select_all else st.multiselect("Configurations to run", ids, default=ids[:1])
    if run_mode == "One configuration first" and selected_ids:
        selected_ids = selected_ids[:1]
    st.caption(f"{len(selected_ids)} configurations selected, including baseline, RSI-confirmed and liquidity-enhanced variants.")
    direction = "Both"
    compare_pa = st.checkbox("Compare PA volume ON and OFF", value=True) if any(s in PA_MODELS for s in selected_ids) else False
    task_ids = [f"{sid}|Both" for sid in selected_ids]
    if compare_pa:
        task_ids += [f"{sid}|Both|NO_VOL" for sid in selected_ids if sid in PA_MODELS]
    max_trades = int(st.number_input("Maximum completed trades per configuration", min_value=1, max_value=10000, value=250, step=1))
    workers = st.selectbox("Execution threads", [1, 2, 4, 8], index=1)
    st.caption(f"{len(task_ids):,} combined BUY/SELL tests (strategy decides direction). {workers} threads; live report on this page.")
    force_retest = st.checkbox("Force retest (new checkpoint)", value=False)
    def request_stop():
        event=st.session_state.get("execution_cancel")
        if event is not None: event.set()
    st.button("Stop execution",on_click=request_stop,key="stop_execution")
    if st.session_state.get("execution_cancel") is not None and st.session_state.execution_cancel.is_set():
        st.info("Stop requested. Start again with identical settings to resume saved checkpoints.")
    geometry_only = st.checkbox("Pattern geometry testing only (no trades)", value=False)
    geometry_trades = st.checkbox("Compare five simulated entry methods",value=True) if geometry_only else False
    if geometry_only and geometry_trades and "geometry_trade_review" in st.session_state:
        trades,summary=st.session_state["geometry_trade_review"]
        st.subheader("Independent entry comparison — last completed simulation")
        st.caption("Overlapping event-study trades, not portfolio returns. Next-open fills, 2R price target, fees and slippage included.")
        st.dataframe(summary,hide_index=True)
        st.download_button("Export entry summary",summary.to_csv(index=False),"geometry_entry_summary.csv","text/csv")
        st.download_button("Export simulated trades",trades.to_csv(index=False),"geometry_entry_trades.csv","text/csv")

    if geometry_only:
        st.subheader("V10 Volume Intelligence")
        if "geometry_review" in st.session_state:
            if st.button("Run V10 volume analysis",key="run_volume_separate"):
                try:
                    from local_geometry_entries import compare_volume
                    found,frame=st.session_state["geometry_review"]
                    with st.spinner("V10: comparing relative volume thresholds"):
                        volume_report,volume_trades=compare_volume(frame,found)
                    st.session_state["geometry_volume_review"]=(volume_report,volume_trades)
                    output=Path.home()/".btc_backtesting"/"geometry_reports"
                    output.mkdir(parents=True,exist_ok=True)
                    volume_report.to_csv(output/"geometry_volume_comparison.csv",index=False)
                    volume_trades.to_csv(output/"geometry_volume_trades.csv",index=False)
                    st.success(f"V10 reports saved to {output}")
                except Exception as exc:
                    st.error("V10 execution failed. See the error below.")
                    st.exception(exc)
        else:
            st.info("Run pattern testing first to prepare candles and formations.")
        if "geometry_volume_review" in st.session_state:
            volume_report,volume_trades=st.session_state["geometry_volume_review"]
            st.caption("Last completed V10 run; threshold 0 is volume OFF on eligible signals.")
            st.dataframe(volume_report,hide_index=True)
            st.download_button("Export V10 volume comparison",volume_report.to_csv(index=False),"geometry_volume_comparison.csv","text/csv",key="volume_persistent")
            st.download_button("Export V10 individual trades",volume_trades.to_csv(index=False),"geometry_volume_trades.csv","text/csv",key="volume_trades_persistent")
            if st.button("Run V11 market structure analysis",key="run_structure"):
                try:
                    from local_geometry_entries import compare_structure
                    found,frame=st.session_state["geometry_review"]
                    with st.spinner("V11: evaluating market regimes"):
                        structure_report,structure_trades=compare_structure(frame,volume_trades)
                    output=Path.home()/".btc_backtesting"/"geometry_reports"
                    output.mkdir(parents=True,exist_ok=True)
                    structure_report.to_csv(output/"geometry_structure_comparison.csv",index=False)
                    structure_trades.to_csv(output/"geometry_structure_trades.csv",index=False)
                    st.session_state["geometry_structure_review"]=(structure_report,structure_trades)
                except Exception as exc:
                    st.exception(exc)
            if "geometry_structure_review" in st.session_state:
                structure_report,structure_trades=st.session_state["geometry_structure_review"]
                st.subheader("V11 market structure results — last completed run")
                st.dataframe(structure_report,hide_index=True)
                st.download_button("Export structure comparison",structure_report.to_csv(index=False),"geometry_structure_comparison.csv","text/csv",key="structure_summary")
                st.download_button("Export structure trades",structure_trades.to_csv(index=False),"geometry_structure_trades.csv","text/csv",key="structure_trades")
                if st.button("Run V12 advanced structure analysis",key="run_advanced_structure"):
                    try:
                        from local_geometry_entries import advanced_structure
                        found,frame=st.session_state["geometry_review"]
                        with st.spinner("V12: confirmed swing analysis"):
                            report,details=advanced_structure(frame,structure_trades)
                        output=Path.home()/".btc_backtesting"/"geometry_reports"
                        output.mkdir(parents=True,exist_ok=True)
                        report.to_csv(output/"geometry_advanced_structure_comparison.csv",index=False)
                        details.to_csv(output/"geometry_advanced_structure_trades.csv",index=False)
                        st.session_state["geometry_advanced_review"]=(report,details)
                    except Exception as exc:
                        st.exception(exc)
                if "geometry_advanced_review" in st.session_state:
                    report,details=st.session_state["geometry_advanced_review"]
                    st.subheader("V12 advanced structure results")
                    st.dataframe(report,hide_index=True)
                    st.download_button("Export V12 comparison",report.to_csv(index=False),"geometry_advanced_structure_comparison.csv","text/csv",key="advanced_summary")
                    st.download_button("Export V12 trades",details.to_csv(index=False),"geometry_advanced_structure_trades.csv","text/csv",key="advanced_trades")
                    st.subheader("V13 frozen strategy validation")
                    from local_geometry_validation import freeze,validate
                    registry_path=Path.home()/".btc_backtesting"/"geometry_reports"/"v13_frozen_registry.json"
                    train_start=st.date_input("Training start",date(2021,1,1),key="v13_train_start")
                    train_end=st.date_input("Training end (exclusive)",date(2022,1,1),key="v13_train_end")
                    def utc_seconds(day):
                        return int(pd.Timestamp(day,tz="UTC").timestamp())
                    if st.button("Freeze qualifying training configurations",key="v13_freeze",disabled=registry_path.exists()):
                        try:
                            if train_end<=train_start: raise ValueError("Invalid training period")
                            _,frame=st.session_state["geometry_review"]
                            if frame.timestamp.min()>utc_seconds(train_start) or frame.timestamp.max()+step<utc_seconds(train_end):
                                raise ValueError("Scan must cover the entire training period")
                            registry=freeze(details,utc_seconds(train_start),utc_seconds(train_end))
                            registry_path.parent.mkdir(parents=True,exist_ok=True)
                            with registry_path.open("x",encoding="utf-8") as handle:
                                json.dump(registry,handle,indent=2,allow_nan=False)
                            st.success(f"Frozen {len(registry['configs'])} configurations")
                        except Exception as exc: st.exception(exc)
                    if registry_path.exists():
                        registry=json.loads(registry_path.read_text(encoding="utf-8"))
                        st.write(f"Frozen configurations: {len(registry['configs'])}")
                        st.download_button("Download frozen registry",registry_path.read_bytes(),registry_path.name,"application/json",key="v13_registry")
                        val_start=st.date_input("Validation start",date(2022,1,1),key="v13_val_start")
                        val_end=st.date_input("Validation end (exclusive)",date(2026,1,1),key="v13_val_end")
                        if st.button("Validate frozen configurations",key="v13_validate"):
                            try:
                                _,frame=st.session_state["geometry_review"]
                                if frame.timestamp.min()>utc_seconds(val_start) or frame.timestamp.max()+step<utc_seconds(val_end):
                                    raise ValueError("Run V12 over the entire validation period first")
                                result=validate(details,registry,utc_seconds(val_start),utc_seconds(val_end))
                                result.to_csv(registry_path.parent/"geometry_validation.csv",index=False)
                                st.session_state["v13_validation"]=result
                            except Exception as exc: st.exception(exc)
                        if "v13_validation" in st.session_state:
                            result=st.session_state["v13_validation"]
                            st.dataframe(result,hide_index=True)
                            st.download_button("Export validation",result.to_csv(index=False),"geometry_validation.csv","text/csv",key="v13_export")


        else:
            output=Path.home()/".btc_backtesting"/"geometry_reports"
            for filename in ("geometry_volume_comparison.csv","geometry_volume_trades.csv"):
                path=output/filename
                if path.is_file():
                    st.download_button("Download previous saved "+filename,path.read_bytes(),filename,"text/csv",key="saved_"+filename)
    if geometry_only and "geometry_review" in st.session_state:
        import plotly.graph_objects as go
        review, candles=st.session_state["geometry_review"]
        st.subheader("Pattern validation — last completed scan")
        pattern=st.selectbox("Pattern to inspect",sorted(review.pattern.unique()))
        subset=review[review.pattern==pattern].reset_index(drop=True)
        number=st.number_input("Formation number",min_value=1,max_value=len(subset),value=1,step=1,key="geometry_review_number_"+pattern)
        record=subset.iloc[int(number)-1]
        anchors=record.swing_indices
        left=max(0,min(anchors)-10); right=min(len(candles),max(anchors)+15)
        view=candles.iloc[left:right]
        dates=pd.to_datetime(view.timestamp,unit="s",utc=True)
        fig=go.Figure(go.Candlestick(x=dates,open=view.open,high=view.high,low=view.low,close=view.close,name="Candles"))
        points=candles.iloc[anchors]
        fig.add_scatter(x=pd.to_datetime(points.timestamp,unit="s",utc=True),y=points.close,mode="markers",name="Geometry anchor candles (close)",marker=dict(size=9,color="orange"))
        fig.update_layout(xaxis_rangeslider_visible=False,height=550)
        st.plotly_chart(fig,use_container_width=True)
        st.write({"Window":int(record.window),"Duration":int(record.duration_bars),"Direction":int(record.side)})
        st.download_button("Export last completed scan",review.to_csv(index=False),"pattern_geometry_results.csv","text/csv",key="geometry_review_export")

    if st.button("Run pattern testing" if geometry_only else "Run backtest", type="primary", width="stretch",
                 disabled=(not geometry_only and (not selected_ids or (htf_enabled and not confirmation_frames)))):
        try:
            if common_step != 60:
                raise ValueError("The current project runner requires 1-minute source candles. Select BTCUSDT-1m daily ZIP archives; the runner aggregates internally to higher entry and HTF intervals.")

            load_status = st.status(
                f"Loading {len(selected_files):,} selected Binance archives…",
                expanded=True
            )
            data = load_cached(selected_files, normalize_candles,
                Path.home() / ".btc_backtesting" / "candles",
                progress=lambda n,total: load_status.update(label=f"Prepared {n:,}/{total:,} archives (cache reused when unchanged)",state="running"),
                rebuild=rebuild_cache)
            window_start = int(pd.Timestamp(start_date, tz="UTC").timestamp()) - 180*86400
            window_end = int(pd.Timestamp(end_date, tz="UTC").timestamp()) + 86400
            data = data[(data.timestamp >= window_start) & (data.timestamp < window_end)].reset_index(drop=True)
            if data.empty or int(data.timestamp.iloc[0]) != window_start or int(data.timestamp.iloc[-1]) != window_end-60:
                raise ValueError("Selected dates or warmup are outside complete candle coverage.")
            diffs = data.timestamp.diff().dropna()
            if len(diffs):
                delta_values = diffs.astype("int64")
                irregular = delta_values[delta_values % 60 != 0]
                missing_minutes = int(((delta_values // 60) - 1).clip(lower=0).sum())
                if len(irregular):
                    examples = irregular.head(5).tolist()
                    raise ValueError(
                        f"Selected BTC history has timestamps off the 1M grid "
                        f"({len(irregular):,} irregular intervals; delta seconds examples: {examples}). "
                        "No automatic timestamp shifting was applied."
                    )
                if missing_minutes == 1:
                    # One isolated absent minute: insert an explicitly synthetic,
                    # zero-volume flat candle at the previous close. This preserves
                    # time alignment without fabricating price movement.
                    gap_idx = int(delta_values[delta_values > 60].index[0])
                    previous = data.loc[gap_idx - 1]
                    synthetic_ts = int(previous["timestamp"]) + 60
                    close = float(previous["close"])
                    synthetic = {
                        "timestamp": synthetic_ts, "open": close, "high": close,
                        "low": close, "close": close, "volume": 0.0
                    }
                    data = pd.concat(
                        [data.iloc[:gap_idx], pd.DataFrame([synthetic]), data.iloc[gap_idx:]],
                        ignore_index=True
                    )
                    gap_utc = pd.to_datetime(synthetic_ts, unit="s", utc=True)
                    st.warning(
                        f"One missing 1M candle was found at {gap_utc}. "
                        "Inserted a synthetic flat candle at the previous close with zero volume. "
                        "This repair is disclosed and may affect indicators around that minute."
                    )
                    diffs = data.timestamp.diff().dropna()
                elif missing_minutes > 1:
                    gap_rows = data.loc[delta_values[delta_values > 60].index[:5], ["timestamp"]].copy()
                    gap_times = pd.to_datetime(gap_rows["timestamp"], unit="s", utc=True).astype(str).tolist()
                    raise ValueError(
                        f"Selected BTC history has {missing_minutes:,} missing 1M candles across "
                        f"{int((delta_values > 60).sum()):,} gaps. First gap end timestamps: {gap_times}. "
                        "Please restore missing daily archive(s); multi-candle gaps are not auto-filled."
                    )
            load_status.update(
                label=f"Loaded {len(data):,} 1M candles (including any disclosed single-candle repair)",
                state="complete"
            )

            step = FRAMES[entry_tf]
            if start_date is None or end_date is None or pd.isna(start_date) or pd.isna(end_date):
                start_date = pd.to_datetime(int(data.timestamp.iloc[0]), unit="s", utc=True).date() + timedelta(days=180)
                end_date = pd.to_datetime(int(data.timestamp.iloc[-1])+60, unit="s", utc=True).date() - timedelta(days=1)
            start_ts = int(pd.Timestamp(start_date).tz_localize("UTC").timestamp())
            end_ts = int((pd.Timestamp(end_date).tz_localize("UTC") + pd.Timedelta(days=1)).timestamp())
            # Keep the selected period plus the available warmup history.
            warm_rows = min(len(data), 180 * 1440)
            run_data = data.iloc[max(0, data.timestamp.searchsorted(start_ts)-warm_rows):]
            run_data = run_data[run_data.timestamp < end_ts].reset_index(drop=True)
            if len(run_data) < 100:
                raise ValueError("Not enough historical candles for warmup and selected date range.")
            if not run_data.timestamp.diff().dropna().eq(60).all():
                raise ValueError("Missing 1M candles in the selected warmup/test window.")
            if geometry_only:
                from local_pattern_geometry import scan_geometry
                frame = build_context(run_data)[entry_tf]
                frame = frame[frame.timestamp + step <= end_ts].reset_index(drop=True)
                progress_bar = st.progress(0)
                status_text = st.empty()
                def geometry_progress(n,total):
                    progress_bar.progress(min(1.0,n/max(1,total)))
                    status_text.write(f"Geometry scan: {n:,}/{total:,} candles")
                found = scan_geometry(frame,progress=geometry_progress)
                found = found[found.detected_at >= start_ts].reset_index(drop=True)
                progress_bar.progress(1.0)
                status_text.write("Geometry scan complete")
                names = [item[0] for item in PA_MODELS.values()]
                counts = found.groupby("pattern").size().reindex(names,fill_value=0)
                st.subheader("Pattern geometry results")
                st.caption("39 experimental detectors; no entry, volume, regime or trade filters.")
                st.bar_chart(counts)
                st.dataframe(counts.rename("Detections").reset_index(),hide_index=True)
                st.dataframe(found,hide_index=True)
                st.caption("Side 0 means direction-neutral geometry; +1 bullish, -1 bearish.")
                if not found.empty:
                    import plotly.graph_objects as go
                    # Persist the scan for interactive inspection on subsequent reruns.
                    st.session_state["geometry_review"]=(found,frame)

                st.download_button("Export geometry results",found.to_csv(index=False),"pattern_geometry_results.csv","text/csv")
                if geometry_trades:
                    from local_geometry_entries import simulate_entries,summarize_entries
                    with st.spinner("Simulating independent entry methods"):
                        trades=simulate_entries(frame,found)
                        summary=summarize_entries(trades)
                    st.session_state["geometry_trade_review"]=(trades,summary)
                    st.subheader("Simulated entry results")
                    st.dataframe(summary,hide_index=True)
                    st.download_button("Download entry summary",summary.to_csv(index=False),"geometry_entry_summary.csv","text/csv",key="geometry_summary_immediate")
                    st.download_button("Download individual trades",trades.to_csv(index=False),"geometry_entry_trades.csv","text/csv",key="geometry_trades_immediate")
                    output=Path.home()/".btc_backtesting"/"geometry_reports"
                    output.mkdir(parents=True,exist_ok=True)
                    trades.to_csv(output/"geometry_entry_trades.csv",index=False)
                    summary.to_csv(output/"geometry_entry_summary.csv",index=False)
                    st.success(f"Both trade reports saved to {output}")
                    from local_geometry_entries import compare_risk
                    with st.spinner("V9: testing 12 structural risk settings"):
                        risk_report=compare_risk(frame,found)
                    risk_report.to_csv(output/"geometry_risk_comparison.csv",index=False)
                    st.session_state["geometry_risk_report"]=risk_report
                    st.subheader("V9 structural risk comparison")
                    st.dataframe(risk_report,hide_index=True)
                    st.download_button("Export V9 risk comparison",risk_report.to_csv(index=False),"geometry_risk_comparison.csv","text/csv",key="risk_immediate")
                    st.info("V10 volume analysis is available separately below after this scan.")
                    st.session_state["geometry_volume_pending"]=True
                    st.rerun()

                return
            htf = tuple(confirmation_frames) if htf_enabled else ()
            cancel=threading.Event()
            st.session_state.execution_cancel=cancel
            folder=Path.home()/".btc_backtesting"/"backend_runs"/uuid.uuid4().hex
            folder.mkdir(parents=True)
            meta={"Start":str(start_date),"End":str(end_date),"Entry":entry_tf,"HTF":", ".join(htf) or "None","Status":"Running","Selected":len(task_ids),"Direction":"Both","Workers":workers,"Max trades":max_trades,"Report version":7}
            (folder/"run.json").write_text(json.dumps({"meta":meta}),encoding="utf-8")
            registry=Path.home()/".btc_backtesting"/"strategy_registry"
            registry.mkdir(parents=True,exist_ok=True)
            digest=hashlib.sha256(pd.util.hash_pandas_object(run_data,index=False).values.tobytes())
            code_files=set(Path(root_str).rglob("*.py"))
            code_files.update(Path(__file__).resolve().with_name(n) for n in ("local_direction_runner.py","local_price_action.py"))
            for f in sorted(code_files):
                if f.is_file():
                    digest.update(str(f).encode()); digest.update(f.read_bytes())
            identity=json.dumps({"asset":"BTC","start":start_ts,"end":end_ts,"entry":entry_tf,"htf":sorted(htf),"direction":"Both","target":max_trades,"fingerprint":digest.hexdigest(),"retest":folder.name if force_retest else ""},sort_keys=True)
            registry_db=registry/"index.sqlite3"
            conn=sqlite3.connect(registry_db,timeout=30)
            conn.execute("CREATE TABLE IF NOT EXISTS results (key TEXT PRIMARY KEY, identity TEXT, task TEXT, summary TEXT, trades TEXT)")
            conn.commit()
            def key_for(task):
                return hashlib.sha256((identity+"|"+task).encode()).hexdigest()
            results={}; trades={}; reused=set()
            for task in task_ids:
                saved=conn.execute("SELECT summary,trades FROM results WHERE key=?",(key_for(task),)).fetchone()
                if saved:
                    results[task]=json.loads(saved[0]); trades[task]=json.loads(saved[1])
                    if results[task]["State"] in ("Completed","Ended below target"): reused.add(task)
            context=build_context(run_data) if len(reused)<len(task_ids) else None
            status=st.empty(); bar=st.progress(0)
            st.caption("Expand a strategy to view its individual trade history.")
            parents={}
            for task in task_ids:
                sid=task.split("|")[0]; parts=sid.split(":")
                scenario=(" / ".join(PA_MODELS[parts[0]]) + (" / Volume OFF" if task.endswith("|NO_VOL") else " / Volume ON")) if parts[0] in PA_MODELS else " / ".join(parts)
                with st.container(border=True):
                    summary=st.empty()
                    with st.expander("Trade details",expanded=False):
                        child=st.empty()
                    parents[task]=(summary,child,scenario)
            def render(task):
                summary,child,scenario=parents[task]
                row=results.get(task,{})
                n=row.get("Resolved",0); w=row.get("Wins",0); l=row.get("Losses",0)
                state="Saved / "+row["State"] if task in reused else row.get("State","Pending")
                rate=f"{100*w/n:.2f}%" if n else "—"
                summary.markdown(f"**{task.split(chr(124))[0]} | {entry_tf} | {scenario}** — {state} | Executions **{n}/{max_trades}** | Pass **{w}** | Fail **{l}** | Win rate **{rate}**")
                rows=[x for x in trades.get(task,[]) if x.get("status") in ("SL","TP2")]
                if rows:
                    frame=pd.DataFrame(rows)
                    frame["status"]=frame["status"].replace({"TP2":"PASS","SL":"FAIL"})
                    frame["Direction"]=frame.get("side",pd.Series(index=frame.index,dtype=str)).replace({"Long":"BUY","Short":"SELL"})
                    frame["Signal UTC"]=pd.to_datetime(frame.get("signal_close",pd.Series(index=frame.index,dtype=float)),unit="s",utc=True,errors="coerce")
                    cols={"Direction":"Direction","Signal UTC":"Signal UTC","reference_entry":"Entry (reference)","stop":"SL","tp2_price":"TP","entry_reason":"Why trade","entry_method":"Entry method","rvol":"RVOL","market_regime":"Regime","mfe_r":"MFE (R)","mae_r":"MAE (R)","rca_hypotheses":"Potential failure causes","post_stop_bars":"Post-stop candles checked","post_stop_target_hit":"Target after SL","status":"Outcome","net_r":"Net R"}
                    child.dataframe(frame.reindex(columns=list(cols)).rename(columns=cols),hide_index=True,width="stretch")
                elif row.get("Error"): child.error(row["Error"])
            for task in task_ids: render(task)
            def execute(task):
                sid,side,*mode=task.split("|"); parts=sid.split(":")
                model=parts[0] if parts[0] in PA_MODELS else STRATEGIES[parts[0]][0]
                db=registry/(key_for(task)+".sqlite3")
                out=run_batch(run_data,model,start=start_ts,end=end_ts,limit=1,variant=parts[1] if len(parts)>1 else None,liquidity=len(parts)>2 and parts[2]=="LIQ",db=db,prepared_context=context,timeframe=entry_tf,confirmation_frames=htf,direction=side,cancel_event=cancel,max_trades=max_trades,use_volume=not mode)
                rows=out["cumulative"]; w=sum(x["status"]=="TP2" for x in rows); l=sum(x["status"]=="SL" for x in rows)
                state="Completed" if out["target_reached"] else "Ended below target" if out["exhausted"] else "Stopped" if out.get("cancelled") else "Running"
                if state=="Running" and not out["resolved"]: raise RuntimeError("No checkpoint progress")
                return {"Strategy":task,"Direction mode":side,"Resolved":w+l,"Wins":w,"Losses":l,"Win rate %":100*w/(w+l) if w+l else None,"Net R":sum(float(x.get("net_r") or 0) for x in rows),"State":state},[dict(x,Configuration=task) for x in rows]
            comparison_slot=st.empty()
            rca_slot=st.empty()
            def publish():
                rows=[row for group in trades.values() for row in group]
                save_report(folder.name,meta,list(results.values()),rows)
                from collections import Counter
                failures=[x for x in rows if x.get("status")=="SL" and x.get("rca_hypotheses")]
                counts=Counter(tag for x in failures for tag in x["rca_hypotheses"])
                if counts:
                    with rca_slot.container():
                        st.subheader("Trade failure intelligence")
                        st.caption("Potential causes can overlap; post-stop observation may be incomplete. Not proven causality.")
                        st.metric("Failed trades with RCA",len(failures))
                        st.bar_chart(pd.DataFrame(counts.items(),columns=["Hypothesis","Count"]).set_index("Hypothesis"))
                if compare_pa:
                    from local_pa_comparison import compare_volume
                    comparison=[]; breakdown=[]
                    for sid in selected_ids:
                        a,b=f"{sid}|Both",f"{sid}|Both|NO_VOL"
                        if a in trades and b in trades:
                            result=compare_volume(trades[a],trades[b])
                            if not result["breakdown"].empty:
                                breakdown.append(result["breakdown"].assign(Strategy=sid))
                            for mode in ("on","off"):
                                comparison.append(dict(Strategy=sid,Volume=mode.upper(),**result[mode]))
                    if comparison:
                        with comparison_slot.container():
                            st.subheader("Volume comparison (provisional until both runs finish)")
                            frame=pd.DataFrame(comparison)
                            st.dataframe(frame,hide_index=True)
                            st.bar_chart(frame.pivot(index="Strategy",columns="Volume",values="estimated_net_R"))
                            st.subheader("Provisional strategy ranking by estimated net R")
                            st.dataframe(frame.sort_values("estimated_net_R",ascending=False),hide_index=True)
                            if breakdown:
                                st.subheader("Direction, regime and entry breakdown")
                                st.dataframe(pd.concat(breakdown,ignore_index=True),hide_index=True)
                finished=sum(x["State"] in ("Completed","Ended below target","Failed") for x in results.values())
                bar.progress(finished/len(task_ids))
                status.write(f'{meta["Status"]} | {finished}/{len(task_ids)} configurations finished | {len(rows)} recorded trades')
            publish()
            todo=iter(task for task in task_ids if task not in reused)
            pool=cf.ThreadPoolExecutor(max_workers=workers)
            pending={}
            def submit(task):
                if task is not None and not cancel.is_set():
                    results.setdefault(task,{"Strategy":task,"State":"Running"})
                    pending[pool.submit(execute,task)]=task
                    render(task)
            def collect(future,task):
                try: results[task],trades[task]=future.result()
                except Exception as exc: results[task]={"Strategy":task,"State":"Failed","Error":str(exc)}
                if results[task]["State"]!="Failed":
                    conn.execute("INSERT OR REPLACE INTO results VALUES (?,?,?,?,?)",(key_for(task),identity,task,json.dumps(results[task],default=str),json.dumps(trades[task],default=str)))
                    conn.commit()
            try:
                for _ in range(workers): submit(next(todo,None))
                while pending and not cancel.is_set():
                    done,_=cf.wait(pending,timeout=0.5,return_when=cf.FIRST_COMPLETED)
                    for future in done:
                        task=pending.pop(future)
                        collect(future,task)
                        render(task)
                        publish()
                        submit(task if results[task]["State"]=="Running" else next(todo,None))
                    if not done:
                        status.write("Running — waiting for next trade. Stop execution to pause.")
                meta["Status"]="Stopped" if cancel.is_set() else "Finished with errors" if any(x["State"]=="Failed" for x in results.values()) else "Finished"
            except BaseException:
                meta["Status"]="Stopped"
                raise
            finally:
                cancel.set()
                pool.shutdown(wait=True,cancel_futures=True)
                for future,task in pending.items():
                    if not future.cancelled(): collect(future,task)
                for row in results.values():
                    if row["State"]=="Running": row["State"]="Stopped"
                rows=[row for group in trades.values() for row in group]
                save_report(folder.name,meta,list(results.values()),rows)
                conn.close()
            publish_ui_count=sum(x["State"] in ("Completed","Ended below target","Failed") for x in results.values())
            status.write(f'{meta["Status"]} | {publish_ui_count}/{len(task_ids)} configurations finished')
            st.dataframe(pd.DataFrame(list(results.values())),hide_index=True,width="stretch")

        except Exception as exc:
            st.exception(exc)

if __name__ == "__main__":
    main()
