# BTC Four Pattern Historical Validation
Research only, not production or paper deployment. Existing Phase 1/2/3 trading rules and parameters preserved; no UI or production edits. This separate Windows-friendly CLI runs frozen research code against your local BTCUSDT USD-M candles. No order flow/funding input in these versions. The package does not contain private candle data.

## Install once
Extract ZIP. Open CMD in the extracted folder, then:
```cmd
python -m pip install -r requirements.txt
```
Python 3.12+ recommended.

## Run 2023 (one-year selection; relative to this development checkpoint)
Only four saved candidates:
```cmd
RUN_SHORTLIST.cmd --candles "E:\BTC_Research\BTCUSDT_USDM\candles" --start 2023-01-01 --end 2023-12-31 --out "results_2023_shortlist"
```
All 418 saved configurations (120 inherited for the three original patterns, 200 inherited Double Top, 90 first Double Top experiments, four each 4H context and prior-trend sensitivity):
```cmd
RUN_ALL.cmd --candles "E:\BTC_Research\BTCUSDT_USDM\candles" --start 2023-01-01 --end 2023-12-31 --out "results_2023_all"
```
Use your actual Binance candles directory. The bundled existing Phase 1 V1.76 / Phase 2 engine reads nested BTCUSDT-1m/5m named CSV/ZIP files and validates continuity, warmup and freeze hashes. Ensure folders contain consecutive earlier warmup candles and the entire requested interval. End date is inclusive UTC. A run creates a new output directory; pick another name if previously used. It will fail rather than silently skip candle gaps. First phase generation can take time; raw-data mode uses the original Stage 2 builder. To rerun from its saved `replay_private.zip` (faster), use:
```cmd
RUN_SHORTLIST.cmd --replay "results_2023_all\replay_private.zip" --start 2023-01-01 --end 2023-12-31 --out "results_2023_recheck"
```

## Next untouched multi-year validation
```cmd
RUN_SHORTLIST.cmd --candles "E:\BTC_Research\BTCUSDT_USDM\candles" --start 2024-01-01 --end 2025-12-31 --out "results_2024_2025"
```
Run the first selection year, choose candidate IDs once, then use untouched years without retuning. The supplied shortlist is the original development shortlist; if you select a different 2023 winner, its configuration ID must be locked before 2024–25 testing. Do not choose new winners on final holdout. Use 2026 only if truly not inspected, otherwise fresh forward paper data. No automatic freeze or production promotion.

## Frozen development shortlist (2020–2022)
|Pattern|Exact inherited configuration|Trades|Win rate|Net USDT|Closed equity DD|
|---|---|---:|---:|---:|---:|
|Bull Flag|BF-L01 / regime_nonconflict_watch|68|45.59%|2940.54|6.73%|
|Bear Flag|BEF-L01 / baseline|43|53.49%|1108.37|3.13%|
|Double Bottom|DB-L01 / regime_nonconflict_baseline|77|70.13%|1762.31|4.56%|
|Double Top|DT-L01 / breakdown / atr_dual_baseline|33|51.52%|832.47|3.44%|

Individual 10,000 USDT starting accounts, not a portfolio. The underlying research versions use distinct entry/exit models, and V010 watch variants can exceed the baseline timeout. These differences are retained, not corrected in this parity package. Every candidate is research-only until independently validated. No strategy parameters were tuned for the bundle. Copies named replay_selected/portable differ only by configuration-selection switches, removing sample-specific candidate counts and handling empty outputs. V001 engine ZIP hash checked against GitHub. Source scripts and development reference reports are retained.

## Output
`four_candidates.csv` is the exact shortlist; `all_results.csv` has either four or all 418 configuration rows. Each engine subfolder retains trade ledgers, metrics and diagnostics. Source/version, entry and variant together identify a configuration. Private replay inputs stay local. A rerun of the bundled shortlist reproduced all four development rows exactly; fresh unseen-data end-to-end run remains for your local machine. No production modifications.
