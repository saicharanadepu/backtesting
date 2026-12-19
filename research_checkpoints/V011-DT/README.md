# Double Top V011-DT — Phase 1/2/3 entry comparison
**Experimental only. No strategy freeze, paper activation, or live execution.**
Separate checkpoint; V001–V010 are unchanged.

## Scope and provenance
BTCUSDT USD-M, 2020-01-01 through 2022-12-31 UTC; archived user replay `replay_20261219_005414_466721.zip`, SHA256 `bbc0a2e82f0ec70afae7ac34d9b683cc8c2e425e0452f6ed9cf2feadbb737288`. Raw candles and Phase 1/2 inputs remain private. This is a repeat of the development sample, not unseen validation.

- Phase 1: consume frozen V1.76 closed 15m/1h/4h structure and regime outputs; require bearish 1h and 4h direction at entry; no new recognition tuning or overrides.
- Phase 2: use 2,327 archived Double Top geometry candidates (unique review IDs, neckline and upper envelope) unchanged, no retrospective outcome labels.
- Phase 3: 15m pattern, 5m completed-bar early, breakdown, retest, displacement, adaptive displacement-or-retest entry; next-open simulation. Nine gates independently: no extra confirmation, closed 15m Supertrend(10,3), 1h momentum, UTC-session candle VWAP proxy, hourly RVOL (1.2× previous 20-hour median), hourly EMA20/50/200 stack, normalized ATR regime (0.8–1.25), VWAP+RVOL+momentum, volatility-dependent combination. Adaptive gates use causal rolling evidence but fixed provisional policy thresholds, not machine learning. Five entry models × nine gates × two exits = 90 configurations.
- Two exits matched for 150-bar/12.5h maximum duration: original 2R, and conditional closed 1h swing-target extension plus 15m protected-level trailing after 1R with bearish direction and momentum. Stop updates next bar only; conservative stop-first collision and gap handling. No extended 1h target actually activated in this sample; the adaptive branch changed trailing only. This is a distinct V011-DT experiment, not claimed full parity with every earlier exit version.
- Separate 10,000 USDT accounts, 1% initial risk per trade capped at account notional, stop 0.25× completed 15m ATR beyond upper envelope, existing 5% distance ceiling, 5bp fee and 2bp slip per side. No funding, tick execution, or true order flow. Closed-equity drawdown is not intratrade portfolio drawdown.

## Results
|Configuration|Trades|Win rate|P&L USDT|Profit factor|Closed equity DD|
|---|---:|---:|---:|---:|---:|
|Original breakdown|122|39.34%|-992.20|0.86|13.70%|
|Original retest|106|34.91%|-1930.10|0.68|23.74%|
|Original displacement|75|38.67%|-736.91|0.83|12.09%|
|Displacement + RVOL|8|75.00%|50.29|1.23|2.10%|
|Breakdown + VWAP/RVOL/momentum|15|60.00%|35.92|1.06|3.36%|
|Displacement + VWAP/RVOL/momentum|7|85.71%|160.79|2.53|1.03%|

Only six of 90 combinations positive, representing three entry/gate combinations with identical results for the paired exit models. The top configuration traded once in 2020 and six times in 2021, **no trades in 2022**. Its apparently high win rate is not credible evidence of robustness; reject production selection. The original two-ATR displacement ceiling previously resulted in zero qualified signals; the new adaptive displacement-or-retest variant does not carry that ceiling, so it is not the old adaptive entry. No higher-target extension activated anywhere. Further research should isolate rejection reasons, check risk-to-neckline distance, and diagnose when strict higher-timeframe direction delays recognition. Avoid automatically weakening the direction rule. Test unseen dates with frozen rules; no further tuning against a holdout.

## Reproduce
Install Python 3.12+, pandas and numpy, then unpack the private replay archive into a local folder. From this checkpoint:
```sh
python replay_double_top.py --replay /path/to/unpacked/replay --out results
python validate.py --replay /path/to/unpacked/replay --out results
```
Validation reconciles all 90 summaries/annual figures with trades, 3 exact archived baseline ledgers, four Supertrend prefix checks, closed-timestamp joins, no overlapping trades, and Phase 1 snapshots for all Double Top candidates. All 6,128 trade rows (repeated across independent configurations; not distinct market trades) link to Phase 2 IDs and have bearish closed Phase 1 context at entry. It does not independently rerun Phase 1 recognition from raw data or validate Phase 2 pattern accuracy. Diagnostic rejection counts can overlap with no-entry counts.

Reports: summary.csv, annual.csv, diagnostics.csv, compressed trade ledger (gzip), validation.txt.
