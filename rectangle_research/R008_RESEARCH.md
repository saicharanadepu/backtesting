# R008 lifecycle — development checkpoint

Same 2020–2022 BTCUSDT USD-M frozen Phase 1 and verified swing origins. R008 is additive; R006 and R007 remain unchanged. Establish R006 candidate with two independent reactions per boundary and fixed levels. After initial recognition, count confirmed extra micro/minor touches only if origin chronologically follows last counted pivot, alternates side, lies within the frozen zone tolerance, and closes traverse the midline across the leg. Same-origin cross-scale duplicates, interior swings, late old origins and ambiguous simultaneous opposite pivots do not count. Maturity occurs at >=3 independent touches on both sides; once matured the stage stays mature without relabeling historical records. Boundary break/sweep is processed before newly confirmed touches on the same close (conservative); breakout and retest retain maturity state. No deadline in candle count. Early maturity is a classifier, not an entry rule.

R008 emits exactly the same 534 non-maturity events as R006, plus eight maturation records. Across 202 candidates, 163 stayed at 2+2, 31 reached 3+2 or 2+3, eight matured (six 3+3, two 4+3). 3 in 2020, 3 in 2021, 2 in 2022. Median recognition-to-maturity lag 3.125 hours; min 1 hour, max 9.75 hours.

| Event | Developing | Mature |
|---|---:|---:|
| Closing breakout |124|6|
| False-breakout event |105|4|
| Retest |68|2|
| Retest expiry |21|2|
| Strict continuation ID |17|0|

Mature formations terminal states: four false-breakout events (including direct sweeps and failed breakout), two retests, two expiry. Lifecycle outcomes are not trade returns. Mature chart review: all eight maturity-close windows, shuffled seed 808, no detector overlay. Six valid-looking, two ambiguous, zero rejects according to same model reviewer. Some overlap prior review datasets; not independent human labels or market-wide precision. Eight is insufficient for strategy certification.

Verification: six maturity-specific synthetic tests passed. Prefix run through 2021-06-30 matched all 242 events, including maturity timestamp (normalized null/date representation). Original R006 recognition and lifecycle events remained identical. No trades, no fees, no P&L, no unseen data used.

Recommendation: retain R008 as two-stage classifier. Strict direction gate excludes all six mature close breakouts; do not simply remove higher-timeframe context. Next compare independently simulated early, breakout and retest research entries (developing/mature separated) using existing 5m replay, 1h direction, 4h context, conservative execution and matched risk rules; preserve recognition caveat and never mark production-ready from these results. Alternatively expand development coverage before drawing recognition conclusions.

Usage: python rectangle_r008.py REPORT_DIR VERIFIED_ORIGINS_CSV OUTPUT_CSV
