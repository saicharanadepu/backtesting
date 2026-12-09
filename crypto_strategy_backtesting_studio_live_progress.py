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
import inspect
import json
import os
import re
import sqlite3
import zipfile
import sys
from pathlib import Path
from datetime import date, timedelta

import pandas as pd
import streamlit as st

st.set_page_config(page_title="Crypto Strategy Backtesting Studio", layout="wide")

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

    d["timestamp"] = parsed_ts.astype("int64") // 10**9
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

def main():
    st.title("Crypto Strategy Backtesting Studio")
    st.caption("Local historical research • no production ledger writes • closed-candle execution")

    st.subheader("1. Select local folders")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Historical candles**")
        if st.button("Browse candle folder", use_container_width=True):
            choose_folder("candle_dir", "Select folder containing downloaded candle CSV / Parquet files")
        candle_dir = st.text_input("Candle folder path", key="candle_dir",
                                   placeholder="D:\\Crypto\\Data\\")
    with c2:
        st.markdown("**Strategy Python files**")
        if st.button("Browse strategy folder", use_container_width=True):
            choose_folder("strategy_dir", "Select folder containing your strategy Python project")
        strategy_dir = st.text_input("Strategy-code folder path", key="strategy_dir",
                                     placeholder="D:\\Crypto\\Strategies\\")

    candle_files = discover_candles(Path(candle_dir)) if candle_dir and Path(candle_dir).is_dir() else []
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
        st.info("Browse to your local candle folder to discover CSV / Parquet files.")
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

    if dated_files:
        available_dates = sorted(dated_files)
        # The complete registry includes variants that require 20 closed weekly
        # candles, while runner.py also requires 99 entry-timeframe candles.
        # Reserve 180 days before the test start so the full strategy set has
        # genuine historical warmup, not synthetic/pre-start data.
        warmup_days = 180
        earliest_valid_start = available_dates[0] + timedelta(days=warmup_days)
        if earliest_valid_start > available_dates[-1]:
            st.error(
                f"Not enough history for the complete strategy registry. "
                f"At least {warmup_days} days of candles before the test start are required."
            )
            return
        d1, d2 = st.columns(2)
        start_date = d1.date_input(
            "Start date (UTC)", value=earliest_valid_start,
            min_value=earliest_valid_start, max_value=available_dates[-1],
            help=f"The full strategy set requires up to {warmup_days} days of prior candle warmup."
        )
        end_date = d2.date_input(
            "End date (UTC, inclusive)", value=available_dates[-1],
            min_value=earliest_valid_start, max_value=available_dates[-1]
        )
        st.caption(
            f"Full-registry warmup: {warmup_days} days. Earliest valid test start: "
            f"{earliest_valid_start}. The selected warmup archives are loaded before this date."
        )
        if start_date > end_date:
            st.error("Start date must be on or before end date.")
            return
        warmup_start = start_date - timedelta(days=warmup_days)
        selected_files = [f for day, group in dated_files.items()
                          if warmup_start <= day <= end_date for f in group]
        st.caption(
            f"Automatically selected {len(selected_files):,} daily archive(s), "
            f"including warmup from {max(available_dates[0], warmup_start)} through {end_date}."
        )
    else:
        selected_file = st.selectbox("Candle file", candle_files,
                                     format_func=lambda x: str(x.relative_to(Path(candle_dir))))
        selected_files = [selected_file]
        st.info("These filenames do not contain YYYY-MM-DD dates; using the selected file only.")
        start_date = None
        end_date = None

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
        "Candle files will be loaded and validated only after you click Run Backtest."
    )

    c = st.columns(3)[2]
    entry_tf = c.selectbox("Entry timeframe", ["1M","5M","15M","30M","1H","4H","1D"], index=1 if common_step <= 300 else 0)
    family = st.selectbox("Strategy family", ["All", "SMC", "DOW"])
    run_mode = st.selectbox("Run mode", ["All selected configurations", "One configuration first"])
    batch_size = st.selectbox("Checkpoint batch size", [10, 25, 50], index=2)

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
        from backtesting_lab.runner import run_batch, DEFAULT_RESULTS, FRAMES, strategy_id
        from backtesting_lab.context import build_context
        if "progress" not in inspect.signature(run_batch).parameters:
            st.error(
                "The selected backtesting_lab/runner.py is an older version and does not expose "
                "the progress callback. Update that runner from the local-backtesting-1m project "
                "before using live scan progress."
            )
            return
        ids = sorted([sid for sid in configuration_ids() if family == "All" or sid.startswith(family)])
    except Exception as exc:
        st.error(f"Could not import the selected strategy project: {exc}")
        return

    select_all = st.checkbox(f"Select all {len(ids)} available configurations", value=True)
    selected_ids = ids if select_all else st.multiselect("Configurations to run", ids, default=ids[:1])
    if run_mode == "One configuration first" and selected_ids:
        selected_ids = selected_ids[:1]
    st.caption(f"{len(selected_ids)} configurations selected, including baseline, RSI-confirmed and liquidity-enhanced variants.")
    peer_file = None
    if any(x.split(":")[0] == "DOW09" for x in selected_ids):
        eth_candle_files = [x for x in candle_files if "ETH" in x.name.upper()]
        if eth_candle_files:
            peer_file = st.selectbox(
                "DOW09 ETH confirmation candles (required)",
                [None] + eth_candle_files,
                format_func=lambda x: "Select ETH 1M candle file" if x is None else str(x.name)
            )
        else:
            st.warning("DOW09 requires ETH 1M confirmation candles. No ETH-named files were found in the selected candle folder. Add ETH archives or deselect DOW09; BTC candles will not be misused as ETH data.")
        if peer_file is None:
            st.warning("DOW09 cannot run until matching ETH minute candles are selected.")

    if st.button("Run backtest", type="primary", use_container_width=True,
                 disabled=(not selected_ids
                           or (any(x.split(":")[0] == "DOW09" for x in selected_ids) and peer_file is None)
                           or (htf_enabled and not confirmation_frames))):
        try:
            if common_step != 60:
                raise ValueError("The current project runner requires 1-minute source candles. Select BTCUSDT-1m daily ZIP archives; the runner aggregates internally to higher entry and HTF intervals.")

            load_status = st.status(
                f"Loading {len(selected_files):,} selected Binance archives…",
                expanded=True
            )
            frames = []
            for idx, archive_path in enumerate(selected_files, start=1):
                frames.append(normalize_candles(archive_path))
                if idx % 100 == 0 or idx == len(selected_files):
                    load_status.update(
                        label=f"Loaded {idx:,}/{len(selected_files):,} candle archives",
                        state="running"
                    )
            if not frames:
                raise ValueError("No candle archives were selected for this date range.")
            data = pd.concat(frames, ignore_index=True)
            data = data.sort_values("timestamp").drop_duplicates("timestamp").reset_index(drop=True)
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
                start_date = pd.to_datetime(int(data.timestamp.iloc[0]), unit="s", utc=True).date()
                end_date = pd.to_datetime(int(data.timestamp.iloc[-1]), unit="s", utc=True).date()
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
            context = build_context(run_data)
            peer_data = None
            if peer_file is not None:
                peer_data = normalize_candles(peer_file)
                if not peer_data.timestamp.diff().dropna().eq(60).all():
                    raise ValueError("DOW09 ETH confirmation file must have continuous 1M candles.")
            overall_progress = st.progress(0.0, text="Preparing strategy execution…")
            status = st.empty()
            live_heading = st.empty()
            live_metrics = st.empty()
            live_table = st.empty()
            scan_progress = st.empty()
            results = []
            all_trades = []
            total_test_bars = max(1, (end_ts - start_ts) // step)

            def render_live_stats(sid, rows, active_trade, scan_bars, current_batch_resolved=None):
                wins_now = sum(x.get("status") == "TP2" for x in rows)
                losses_now = sum(x.get("status") == "SL" for x in rows)
                resolved_now = wins_now + losses_now
                win_rate_now = (100.0 * wins_now / resolved_now) if resolved_now else 0.0
                net_r_now = sum(float(x.get("net_r") or 0) for x in rows)
                open_now = int(bool(active_trade))
                live_heading.markdown(f"### Live execution · `{sid}`")
                with live_metrics.container():
                    a, b, c, d, e = st.columns(5)
                    a.metric("Candles evaluated", f"{min(scan_bars, total_test_bars):,}+")
                    b.metric("Resolved trades", f"{resolved_now:,}")
                    c.metric("Wins / losses", f"{wins_now:,} / {losses_now:,}")
                    d.metric("Win rate", f"{win_rate_now:.2f}%" if resolved_now else "—")
                    e.metric("Net R", f"{net_r_now:+.3f}")
                    f, g, h = st.columns(3)
                    f.metric("Open trade", "Yes" if open_now else "No")
                    g.metric("Current batch resolved", current_batch_resolved if current_batch_resolved is not None else "—")
                    h.metric("Target", f"{resolved_now}/250")
                live_table.dataframe(
                    pd.DataFrame([{
                        "Strategy": sid,
                        "Scanned (minimum)": min(scan_bars, total_test_bars),
                        "Scan progress (approx.)": f"{min(100.0, 100.0 * scan_bars / total_test_bars):.2f}%",
                        "Resolved": resolved_now,
                        "Wins": wins_now,
                        "Losses": losses_now,
                        "Win rate %": round(win_rate_now, 2) if resolved_now else None,
                        "Open": open_now,
                        "Net R": round(net_r_now, 3),
                    }]),
                    use_container_width=True,
                    hide_index=True,
                )

            for i, sid in enumerate(selected_ids):
                parts = sid.split(":")
                base_id = parts[0]
                model = STRATEGIES[base_id][0]
                variant = parts[1] if len(parts) > 1 else None
                liquidity = len(parts) > 2 and parts[2] == "LIQ"
                status.info(f"Running {sid} ({i+1}/{len(selected_ids)})")
                scan_state = {"bars": 0, "last_rows": [], "active": None, "batch_resolved": 0}

                def on_batch_progress(resolved_in_batch, batch_limit):
                    # runner.py checkpoints and invokes this callback every 100 scanned bars.
                    scan_state["bars"] += 100
                    scan_state["batch_resolved"] = int(resolved_in_batch)
                    approx_through = pd.to_datetime(
                        start_ts + scan_state["bars"] * step, unit="s", utc=True
                    )
                    scan_progress.progress(
                        min(0.999, scan_state["bars"] / total_test_bars),
                        text=(
                            f"{sid}: at least {scan_state['bars']:,} entry candles evaluated "
                            f"(approx. through {approx_through}); "
                            f"{resolved_in_batch}/{batch_limit} resolved in current batch. "
                            "Progress is refreshed at each 100-candle checkpoint."
                        ),
                    )
                    render_live_stats(
                        sid, scan_state["last_rows"], scan_state["active"],
                        scan_state["bars"], resolved_in_batch
                    )

                result = None
                # Resume small checkpoint batches so metrics refresh between resolved-trade batches.
                while True:
                    result = run_batch(
                        run_data, model, start=start_ts, end=end_ts,
                        limit=min(int(batch_size), 250), variant=variant,
                        liquidity=liquidity,
                        db=Path("local_backtest_results_" + str(start_ts) + "_" + str(end_ts) + ".sqlite3"),
                        prepared_context=context, timeframe=entry_tf,
                        confirmation_frames=tuple(confirmation_frames) if htf_enabled else (),
                        progress=on_batch_progress,
                    )
                    rows = result["cumulative"]
                    scan_state["last_rows"] = rows
                    scan_state["active"] = result.get("active")
                    wins = sum(x.get("status") == "TP2" for x in rows)
                    losses = sum(x.get("status") == "SL" for x in rows)
                    resolved_total = wins + losses
                    net_r = sum(float(x.get("net_r") or 0) for x in rows)
                    render_live_stats(sid, rows, result.get("active"), scan_state["bars"], result.get("resolved", 0))
                    overall_progress.progress(
                        (i + min(0.99, resolved_total / 250.0)) / len(selected_ids),
                        text=f"Configuration {i+1}/{len(selected_ids)} · {sid} · {resolved_total}/250 resolved trades",
                    )
                    if result.get("target_reached") or result.get("exhausted"):
                        break
                    if result.get("resolved", 0) == 0 and not result.get("active"):
                        break

                rows = result["cumulative"]
                all_trades.extend(rows)
                wins = sum(x.get("status") == "TP2" for x in rows)
                losses = sum(x.get("status") == "SL" for x in rows)
                n = wins + losses
                net_r = sum(float(x.get("net_r") or 0) for x in rows)
                results.append({"Strategy":sid, "Resolved":n, "Wins":wins, "Losses":losses,
                                 "Win rate %":round(100*wins/n,2) if n else None,
                                 "Net R":round(net_r,3), "Active":bool(result.get("active")),
                                 "History exhausted":result.get("exhausted"),
                                 "250 target reached":result.get("target_reached")})
                overall_progress.progress((i+1)/len(selected_ids),
                                          text=f"Completed {i+1}/{len(selected_ids)} configurations")
            status.success("Execution finished.")
            report = pd.DataFrame(results)
            st.subheader("Strategy results")
            st.dataframe(report, use_container_width=True, hide_index=True)
            st.download_button("Download results CSV", report.to_csv(index=False),
                               file_name="strategy_backtest_summary.csv", mime="text/csv")
            st.subheader("Trade history")
            if all_trades:
                trades_df = pd.DataFrame(all_trades)
                st.dataframe(trades_df, use_container_width=True, hide_index=True)
                st.download_button("Download trade history CSV", trades_df.to_csv(index=False),
                                   file_name="strategy_trade_history.csv", mime="text/csv")
            else:
                st.info("No trades were generated in this date range. The scan may have found no valid setups.")

        except Exception as exc:
            st.exception(exc)

if __name__ == "__main__":
    main()
