# R010 adaptive trailing and profitable momentum exit — 2020–2022

Same causal R008 entries, 5m OHLCV, 15m setup, 1h/4h direction, risk/fees/slippage as R008. Fixed baseline exactly reproduced common fields of all 16 cohort summaries. Four exit variants kept independent:

- Fixed R008 stop and 2R target.
- Frozen-style step: after favorable closed price reaches 1R, ratchet stop to entry; after 1.5R lock 0.5R. These are gross R levels, not cost-neutral.
- Adaptive: same activation and step floor, then best favorable closed price minus/plus 2 prior ATR, monotonic only. Uses normalized ATR and R rather than absolute currency or date. New stop becomes effective next candle; cannot use high/low ordering retrospectively.
- Adaptive + momentum: after at least 1R favorable close, if presently gross profit exceeds estimated fees/slippage and an opposing body exceeds 0.5 ATR and closes beyond last candle's opposite extreme, schedule exit at next open (existing gap stop/target takes precedence). Price gaps and costs can still turn a planned profitable exit negative. No future candle used. Remains experimental, not exact frozen legacy code.

All retain fixed 2R target for controlled exit comparison.

| Developing breakout, context | Trades | Wins | Net USDT | PF | Closed DD |
|---|---:|---:|---:|---:|---:|
| Fixed |31|5|-2423.10|0.2571|25.71%|
| Frozen-style step |31|6|-1923.03|0.2801|21.02%|
| Adaptive ATR |31|6|-1815.27|0.3205|20.11%|
| Adaptive ATR + momentum |31|10|-1517.75|0.4175|17.62%|

Same developing/full filters: 25 trades; fixed -1959.62; step -1509.58; ATR -1488.86; ATR+momentum -1432.41. Retest deteriorated with steps/trailing: context -557.06 fixed vs -696.40 ATR+momentum; full -452.38 fixed vs -591.72. Early modestly improved, fakeout unchanged. No profitable cohort. Do not claim exit logic solves weak entry follow-through. Six unit tests confirm activation and monotonic mirrored trailing. Fixed baseline parity passed; R010 historical prefix through 2021-06-30 reproduced 37 previously closed trades per exit variant. Only 15m/5m tested, no unseen dates or other setup timeframes verified. No funding/liquidation, no deployment.

Run: python rectangle_trailing_replay.py REPORT_DIR R008_EVENTS_CSV OUTPUT_DIR
