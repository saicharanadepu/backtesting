# R008 experimental execution baseline — 2020–2022

BTCUSDT USD-M 5m open-timestamp candles converted to close timestamps; R008 15m events, last-closed 1h/4h trend. Frozen Phase 1 and R008 recognition unchanged. No live orders. All available 2020–2022 date coverage processed, development only.

Independent 16 cohorts: early, breakout, retest, fakeout × developing/mature × context/full. Context requires aligned current 1h, nonopposing known 4h (direction, transitional or sideways), directional 5m body and valid side/location. Full adds RV >=1.2 vs prior 20-bar volume median, signed candle body >=0.2 prior ATR, UTC session candle-approximate VWAP alignment. Does not require the separate stricter prior-15m continuation tag; this is a separate experimental comparison. For early, confirmed boundary touch and rejection; 2R target must fit in the range. Fakeout is reentry inside range and first subsequent closed 5m confirmation; retest analogous confirmation beyond broken level. Breakout waits for a closed 5m continuation after 15m event and before lifecycle termination; no entry on event close. All entries use next 5m open. ATR-based boundary/confirmation-extreme stop plus 0.25 ATR. Fixed $100 nominal risk, $10,000 separate start equity per cohort, notional cap 10x equity, 2R target, one active trade per cohort, no shared portfolio. Fee 5 bps each side, slippage 2 bps each side assumptions, gap stops and conservative stop-first if both touched. No funding, actual fee tier, liquidation, true orderflow, trailing exit or mark-to-market drawdown modeled. Reported drawdown is closed-equity only; costs may exceed nominal risk. These are hypothetical assumptions, not approved production settings.

| Developing cohort | Context trades/wins/net | Full trades/wins/net |
|---|---|---|
| Breakout | 31 / 5 / -2423.10 | 25 / 4 / -1959.62 |
| Early | 8 / 1 / -807.05 | 2 / 0 / -263.97 |
| Retest | 9 / 2 / -557.06 | 6 / 1 / -452.38 |
| Fakeout | 6 / 1 / -570.22 | 0 / 0 / 0 |

Mature: only two context trades (one early -156.12, one fakeout -148.16), both stopped; no full entries or mature break/retest entries. No-trade cohort has no meaningful win rate. All nonempty cohorts negative. P&L not summed because variants overlap and have separate accounts.

Breakout context: 26 stops and 5 targets; 6 stopped within three 5m bars; median initial stop distance 50.35 bps, median assumed round-trip fee ~19.9% of nominal price risk before slippage. Breakout full: 21 stops and 4 targets; median stop distance 57.90 bps, fee ~17.3% of nominal price risk. Fee drag contributes but primary problem is low target-hit rate. Next investigate market structure/entry timing, stop placement, range width vs execution costs, and direction/momentum regime; compare MFE/MAE and orderflow availability before defining an independent challenger. Do not choose parameters based solely on development P&L or touch holdout. No production changes.

Six unit tests pass (gap stop, pessimistic same-bar stop, fees, HTF opposition, inside fakeout, one active trade). Real chronological prefix through 2021-06-30: 45 signal records and 37 previously closed trades match full replay. No result certification beyond this audit.

Run: python rectangle_trade_replay.py REPORT_DIR R008_EVENTS_CSV NEW_OUTPUT_DIR
