# Phase 1 extension: Elliott Wave Intelligence

Status: proposed research specification, not implemented or backtested. Preserve frozen Phase 1 and Phase 2 unchanged. Independent optional module consuming confirmed adaptive swing events.

## Causal wave engine
Maintain competing bullish/bearish impulse and ABC correction candidates with wave degree, pivot timestamps, confirmation timestamps, confidence and invalidation. Use adaptive Phase 1 swings, not fixed candle counts. For standard impulses: wave 2 cannot retrace beyond wave 1 origin; wave 3 must exceed wave 1 endpoint and cannot be shortest of waves 1, 3, 5 once all are known; wave 4 cannot overlap wave 1 price territory (exclude diagonals in initial scope). Mirror for bearish impulses. Fibonacci retracements/extensions are soft features, not mandatory rules. Do not label an unfinished wave as confirmed; preserve historical emitted labels and record later invalidation separately. No future pivots or retrospective relabeling in backtest decisions.

## Experimental scenarios
1. Wave 2 completion / candidate wave 3 continuation: structure break, displacement, volume and optional Supertrend/VWAP confirmation.
2. Wave 4 completion / candidate wave 5 continuation: directional context and flag breakout; track reduced momentum and exhaustion risk.
3. Wave 5 exhaustion: divergence, Double Top or bearish/bullish structure transition; no reversal entry without confirmation.
4. ABC correction completion: test resumption of higher-degree trend after confirmed structure transition. Initially test simple zigzag candidates; other corrective structures remain unclassified.

## Integration and validation
Use 4H/1H context, 15m setup, 5m entry; only closed data available at decision time. Compare frozen Phase 1 baseline against Phase 1 + wave confidence, then wave hard filter, and independent wave setups. Keep Phase 2 Bull Flag, Bear Flag, Double Top rules unchanged. Compare matched execution, fees, slippage, funding and risk controls. Measure regime accuracy against independently annotated samples, wave confirmation latency, invalidations, missed moves, trade count, net P&L, profit factor and drawdown. Develop 2020–2023; validate 2024–2025 unchanged; 2026 only if genuinely untouched, otherwise new holdout. Freeze thresholds before validation. No production changes or profitability claims. Exact engine interfaces and adaptive scoring require inspection of frozen code and synchronized candles before implementation.
