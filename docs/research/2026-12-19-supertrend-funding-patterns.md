# BTC futures — Supertrend, volume, funding and pattern research

Date: 2026-12-19. Status: proposed, not implemented or backtested. Preserve frozen Phase 1 and Phase 2 and existing production configurations. Paper/backtest only.

## Architecture
- Phase 1: causal adaptive swing/Dow/SMC regime; distinguish broad directionless consolidation from local flag consolidation. Block new trades in broad sideways regimes. Use closed 1H/4H context, 15m setup and 5m execution. Do not require established bearish trend before detecting a Double Top; require confirmed bearish transition and test higher-timeframe alignment separately.
- Phase 2: frozen Bull Flag, Bear Flag, Double Top detectors, independently evaluated.
- Phase 3: Supertrend, relative volume, momentum and VWAP as experimental entry/exit confirmations. Initial Supertrend ATR period 10, multiplier 3; RVOL > 1.5 versus prior 20 closed bars (proposed baseline). Test Supertrend entry-only, exit-only and both; never loosen existing protective stop.

## Experiment matrix
- A: standalone Supertrend; B: + volume; C: + Phase 1 regime; D: + both.
- V1: frozen pattern baseline; V2: + Supertrend and volume; V3: V2 + funding hard filter; V4: V2 + funding confidence score; V5: V4 + open interest and squeeze context.
- Keep momentum/VWAP settings identical across matched comparisons; test incremental changes separately. Independent strategy IDs and per-pattern statistics.

## Funding and OI hypotheses
Positive funding indicates longs pay shorts; negative indicates shorts pay longs, not a deterministic direction signal. Moderate aligned funding may support trend hypothesis; extreme positive funding can signal crowded longs, extreme negative crowded shorts. Negative funding + bullish flag breakout may indicate short squeeze; extreme positive funding + Double Top bearish breakdown may indicate long liquidation risk. OI changes indicate positioning activity, not which side initiated it; price/OI combinations are proxies, not proof of liquidation.

Proposed causal starting thresholds: trailing 90-day funding distribution, 10th/90th percentiles for extremes; minimum 30 days of prior observations. Hard-filter variant rejects longs in extreme positive funding and shorts in extreme negative funding; score variant uses crowding as a penalty and opposing crowding with confirmed breakout as a bonus. Test thresholds on development data only. OI variant uses normalized trailing OI changes, price and volume confirmation; missing OI must not be fabricated. Exact score weights and OI thresholds to be frozen before validation.

## Data and evaluation
Binance BTCUSDT perpetual futures candles, timestamped funding and historical OI; align UTC and use only values actually published by decision time. Funding cash flows at actual settlement times while positions are held. No lookahead, no repainting; next executable price, fees, slippage, one active trade, both directions, existing risk controls and baseline 1:2 RR where applicable. Use matched coverage for OI comparisons; report missing history and exclusions.

Develop 2020–2023; validate 2024–2025 unchanged; final 2026 holdout only if genuinely untouched, otherwise reserve new unseen data. Compare net P&L, win rate, trade count, profit factor, max drawdown, false/missed/delayed setups, regime-specific results, funding costs and squeeze outcomes. Include ablations and out-of-sample robustness. No production deployment or claim of profitability until verified.
