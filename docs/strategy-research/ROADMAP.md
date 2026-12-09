# Project BTC — Automated Strategy Research & Optimization Program

Status: Planning; no implementation stages certified complete.
Scope: BTC first, 39 patterns, 15m pilot, BUY/SELL independently. Preserve existing strategies and configurations.

## Stage gates
- [ ] 01 Audit existing Liquidity Sweep Reversal V1–V5, data integrity, duplicate trades, fees, slippage, confirmed candles; recover missing V4/V5 reports. Freeze baseline.
- [ ] 02 Shared market intelligence: causal trend, range, volatility, liquidity, volume and structure classifications; test without lookahead.
- [ ] 03 Automated experiment engine: bounded candidate search, reproducible seeds, cached indicators, CPU/memory budgets, checkpoint/resume, deduplication, no separate monitor process.
- [ ] 04 Pilot Strategy 01 on BTC 15m: six side/regime combinations (BUY/SELL × bullish/bearish/sideways); compare early/breakout/retest and entry/exit/risk parameters.
- [ ] 05 Independent validation: six-month development window, chronological walk-forward validation, untouched holdout, then broader 1/3/5/10-year coverage where reliable instrument data exists. Account for multiple testing, fees, slippage and sample uncertainty.
- [ ] 06 Regression protection: immutable champion configurations, compare challengers on identical data, reject regressions, preserve rollback.
- [ ] 07 Expand to remaining 38 patterns, one at a time; audit overlap; record rejected patterns rather than force profitability.
- [ ] 08 Complete remaining timeframes in strict order: 30m, 1h, 4h, 1D, 1W; repeat the full 39-strategy research and validation cycle before advancing.
- [ ] 09 Strategy selection and portfolio simulation: causal regime routing, no-trade option, correlated exposure and duplicate signal controls.
- [ ] 10 Forward paper trading, drift monitoring and final review before any live deployment.

## Completion rule
Complete each stage only after evidence, reproducible test results, review and documented decision. No guaranteed profitability. Promote candidates only with robust net expectancy, adequate sample, acceptable drawdown and independent validation; define thresholds before testing. Do not tune on final holdout.

## Experiment summary template
Strategy ID | Version | Timeframe | Side | Regime | Change | Profitable? | Better than previous/champion? | Lessons | Retain/reject | Next step | Config/commit/report reference.
Keep raw reports separately; export configurations and retain historical versions.

## Current pilot history (conversation summary; original reports not independently verified)
- V1: original baseline, reported unprofitable.
- V2: adaptive entry and regime intelligence; reported reduced losses, still unprofitable.
- V3: duplicate prevention and failure diagnostics; reported further reduced losses, still unprofitable.
- V4/V5: complete comparison pending recovery. Do not infer ranking.
- Current action: Stage 01; recover reports and verify comparable baseline before further optimization.

Update this roadmap and per-strategy summaries after every completed stage. Documentation only; no runtime changes.

## Project BTC timeframe tracker
| Timeframe | Strategies reviewed | Status |
|---|---:|---|
| 15m | 0/39 certified complete | In progress: Strategy 01, audit |
| 30m | 0/39 | Pending |
| 1h | 0/39 | Pending |
| 4h | 0/39 | Pending |
| 1D | 0/39 | Pending |
| 1W | 0/39 | Pending |

Research order is timeframe-first: finish all 39 strategy decisions (validated or rejected) at each timeframe before advancing. Each timeframe has independent BUY/SELL and regime results, configuration history and completion evidence. Total: 234 strategy/timeframe combinations, each with six primary side/regime scenarios. Reuse shared infrastructure, not unvalidated parameters.
