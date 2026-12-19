"""Additive BTC2409 local Streamlit page; frozen strategy code is not modified."""
from datetime import date, datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

import pandas as pd

ROOT = Path(__file__).resolve().parent
ENGINE = ROOT / "historical_validation_engine" / "run_historical.py"
SETTINGS = Path.home() / ".btc_intelligence_v1" / "settings.json"
REPORTS = Path.home() / "Downloads" / "BTC_Research_Reports" / "four_pattern_validation"
PATTERNS = ("Bull Flag", "Bear Flag", "Double Bottom", "Double Top")
IDS = {"BF-L01", "BEF-L01", "DB-L01", "DT-L01"}


def default_folder(state):
    if state.get("candle_dir"):
        return str(state["candle_dir"])
    try:
        saved = json.loads(SETTINGS.read_text(encoding="utf-8"))["data"]
        if saved:
            return str(saved)
    except (OSError, KeyError, ValueError, TypeError):
        pass
    return str(ROOT / "data")


def runner_args(source, start, end, output):
    source = Path(source).expanduser().resolve()
    if not (source.is_dir() or (source.is_file() and source.suffix.lower() in {".csv", ".zip"})):
        raise ValueError("Select an existing Binance candle folder or a CSV/ZIP file.")
    if end < start:
        raise ValueError("End date must be on or after start date.")
    if not ENGINE.is_file():
        raise ValueError("Missing historical validation engine. Extract the complete ZIP.")
    if Path(output).exists():
        raise ValueError("Choose a new report directory.")
    return [sys.executable, "-u", str(ENGINE), "--candles", str(source),
            "--start", start.isoformat(), "--end", end.isoformat(),
            "--mode", "shortlist", "--out", str(output)]


def read_results(output):
    frame = pd.read_csv(Path(output) / "four_candidates.csv")
    if len(frame) != 4 or set(frame["pattern"]) != set(PATTERNS) or set(frame["candidate"]) != IDS:
        raise ValueError("Expected exactly the four locked configurations.")
    return frame.set_index("pattern").loc[list(PATTERNS)].reset_index()


def tail(path, max_bytes=10000):
    try:
        with path.open("rb") as f:
            f.seek(max(0, path.stat().st_size - max_bytes))
            return f.read().decode("utf-8", errors="replace")
    except OSError:
        return ""


def show_result(st, output, log):
    if not (output / "four_candidates.csv").is_file():
        st.info("No completed result yet. If a run is active, refresh this page after it finishes.")
        if log.is_file():
            st.code(tail(log), language="text")
        return
    try:
        frame = read_results(output)
    except (OSError, ValueError, KeyError) as exc:
        st.error(f"Invalid report: {exc}")
        return
    st.subheader("Four-pattern results")
    st.caption("Separate 10,000 USDT starting balances per candidate; not a shared portfolio. Historical research only.")
    st.dataframe(frame, hide_index=True, use_container_width=True)
    st.download_button("Download four-pattern comparison CSV", (output / "four_candidates.csv").read_bytes(),
                       "four_candidates.csv", "text/csv", key="fpv_summary_download")
    st.caption(f"Full trade reports and run metadata: {output}")


def render(st, choose_folder):
    st.subheader("Four-pattern historical validation")
    st.caption("Bull Flag · Bear Flag · Double Bottom · Double Top | 4H/1H context · 15m setup · 5m entry")
    st.caption("Frozen research configurations. No parameter optimization or production orders.")
    key = "fpv_candle_dir"
    if key not in st.session_state:
        st.session_state[key] = default_folder(st.session_state)
    if sys.platform == "win32" and st.button("Browse candle folder", key="fpv_browse"):
        choose_folder(key, "Select BTC historical candles")
    source = st.text_input("Candle file or folder path", key=key)
    st.caption("Use Binance BTCUSDT USD-M 1m or 5m CSV/ZIP archives with continuous coverage and earlier warmup data. Dates are inclusive UTC.")
    left, right = st.columns(2)
    with left:
        start = st.date_input("Start date", value=date(2023, 1, 1), key="fpv_start")
    with right:
        end = st.date_input("End date", value=date(2023, 12, 31), key="fpv_end")
    if st.button("Run four patterns", key="fpv_run", type="primary"):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:8]
        output = REPORTS / stamp
        log = REPORTS / (stamp + ".log")
        try:
            args = runner_args(source, start, end, output)
            REPORTS.mkdir(parents=True, exist_ok=True)
            st.session_state["fpv_last_run"] = str(output)
            live = st.empty()
            with log.open("wb") as handle:
                process = subprocess.Popen(args, cwd=str(ENGINE.parent), stdout=handle, stderr=subprocess.STDOUT)
                with st.spinner("Running frozen Phase 1 → Phase 2 → Phase 3…"):
                    while process.poll() is None:
                        live.code(tail(log) or "Preparing historical candles…", language="text")
                        time.sleep(2)
                live.empty()
            if process.returncode:
                st.error(f"Validation failed (exit {process.returncode}). No candidate was promoted.")
                st.code(tail(log), language="text")
                return
            st.session_state["fpv_saved_run"] = output
            st.success("Four-pattern historical validation completed.")
        except (OSError, ValueError) as exc:
            st.error(str(exc))
            return
    runs = sorted((p for p in REPORTS.glob("*") if p.is_dir()), reverse=True)
    if runs:
        most_recent = st.session_state.get("fpv_last_run")
        index = next((i for i, p in enumerate(runs) if str(p) == most_recent), 0)
        selected = st.selectbox("Saved historical run", runs, index=index, format_func=lambda p: p.name, key="fpv_saved_run")
        show_result(st, selected, REPORTS / (selected.name + ".log"))
