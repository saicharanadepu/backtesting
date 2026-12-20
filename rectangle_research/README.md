# Rectangle research R001 — experimental detection and lifecycle

Baseline: BTC2409_Four_Pattern_Validation.zip (Dec 19), existing frozen Q143/V1.76 Phase 1. This is an additive research module, not a replacement for production or any frozen strategy. The old fixed-window rectangle detection remains intact for comparison.

## Run
Install the folder into the root of the existing BTC2409 source package. From that root, use an existing Phase 1 report (e.g. a four-pattern run's phase12_private directory):
```cmd
python rectangle_research\rectangle_detector.py "C:\path\to\phase12_private" "rectangle_events.csv" --start 2020-01-01 --end 2023-12-31
```
Or generate a fresh Phase 1 report by extracting historical_validation_engine/V001/engine.zip to a separate folder and invoking its app/locked_engine/locked_retest.py with local Binance candle path, --stage 1, --start, --end and --out. Keep at least 400 complete 4h warmup candles. The detector rejects a nonempty Phase 1 issues.csv.
Tests: from rectangle_research, python -m unittest -v.

## Rules
- Two alternating, independent confirmed minor highs and lows from the frozen adaptive Phase 1 output, not a fixed candle-length pattern.
- Anchor zone medians; initial experimental width 2–12 prior ATR, max within-zone dispersion 0.55 ATR; close containment and 0.25 ATR break/sweep margin. These are provisional development settings and not optimized or frozen.
- Freeze boundaries at recognition. Emit events only on closed candles. No retrospective relabeling. One active rectangle; after a break, expire the retest once price has moved a full rectangle width without retesting.
- Record prior 15m/1h/4h trend, current 1h/4h context for continuation classification, relative volume, body momentum and UTC session OHLCV VWAP as evidence. VWAP is a candle-derived approximation.
- Four independent strategy IDs in event export: RECT-BULL-BR, RECT-BEAR-BR, RECT-FAKEOUT, RECT-RETEST. These are setup classifications, not executed orders. Early entries, 5m confirmation, entry gates, stop/target, fees, funding, one-active-trade portfolio and P&L backtest are next-stage work, not implemented here.
- Geometry can overlap with horizontal ranges and needs independent chart labels to validate distinction. No claim of profitability or expert-calibrated thresholds.

## Verification
Synthetic unit tests: horizontal rectangle, sloped rejection, non-independent reactions, breakout/retest, sweep reversal, failed breakout, and prefix equality across 21 cutoffs. No historical BTC accuracy or trading results certified. Development 2020–2023; validation 2024–2025 unchanged; use a genuinely untouched holdout thereafter. No production deployment.
