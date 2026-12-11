# Strategy research protocol

Recorded 2026-12-11. Apply the same workflow to every strategy and timeframe, independently by BUY/SELL and uptrend/downtrend/consolidation. Preserve legacy strategies and exact configurations. Start with Liquidity Sweep Reversal 15M; complete the workflow before expanding. No arbitrary global version coupling.

## Standard workflow
1. Freeze baseline, data dates, source fingerprints, code commit, fees/slippage, execution policy and configuration IDs.
2. Reproduce baseline; audit pattern detection, causal regime labels, overlapping trades and missed entries.
3. Analyze wins, losses, timeouts, MFE/MAE, structural stops, volume, momentum and available order flow (delta/CVD/footprint). Record missing evidence explicitly.
4. Optimize individual parameters, then combine supported improvements. Preserve rejected experiments and reasons.
5. Compare trade count, win/loss, net R, expectancy, PF, drawdown against previous and best validated versions. Never rank by win rate alone.
6. Validate on chronological unseen data, freeze candidates before holdout; avoid holdout tuning. Expand history as reliable data permits.
7. Save stage reports, compact final analysis, exact configs, version and run ID. Fresh retest by default; resume only compatible interrupted runs. Never report success with zero evaluations.

## Run tracking convention
research_tracking/<pattern-slug>/<timeframe>/<version>/<run-id>/summary.json plus configs and experiment summaries. Keep raw candles, large trade archives and secrets local; record hashes and paths instead. Record each run as completed, failed, interrupted or unverified; never invent metrics. Per-pattern versions independent; shared engine version separate. Apply identical workflow to all patterns, not identical optimized parameters.

## Initial historical notes (reported in chat; not independently reproduced here)
- LSR 15M, June–December 2020: 1602 detections, 4238 alternative trade records, 1841 training configurations, 360 adaptive, zero qualified. Alternative records are not independent portfolio trades.
- Six frozen research candidates, net R / trades: uptrend BUY +11.52/61, SELL +1.50/1; downtrend BUY +1.34/5, SELL +5.48/13; consolidation BUY +6.07/40, SELL +1.84/1. None validated; sparse samples especially unreliable.
- V1.2 focused run July 1–December 31 2020: exported evaluations empty; no verified historical improvement.
- V1.2.1 reporting fix reported synthetic smoke test 6 candidates, 90 experiments; historical run pending. Automatic per-pattern registry and automatic Git run logging not yet verified or implemented.
