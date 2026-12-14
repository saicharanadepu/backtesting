# Volatility regimes — research note

Source: RealVol Strategies, issue 1, Four-Wheel Drivers of Volatility (updated October 1, 2017), VolatilityStrategies1.pdf. Physical pages 1–4 of 4 reviewed, text and rendered images including formula and cone chart.

## Section insights
- pp. 1–2: Volatility has a long-run tendency toward typical levels, but the distribution depends on measurement horizon. The SPY cone illustrates wider short-horizon dispersion; historical extremes are not future bounds. The displayed realized-volatility estimator annualizes the root mean square of returns using 252 trading days. BTC requires a consistent 24/7 calendar and return sampling convention.
- p. 3: Persistence and longer-horizon mean reversion can coexist. Unexpected shocks and scheduled-event resolution are distinct regime transitions; implied and realized volatility need not move together. Direction and volatility forecasts are different tasks.
- p. 4: Historical percentile exceedance is not a guaranteed probability of profit. Rare large losses, execution and changing distributions can overwhelm frequent wins. The article's hypothetical SPY volatility-futures example is not evidence of BTC perpetual profitability.

## Proposed BTC mapping (not audited implementation)
- Phase 1: validate continuous UTC candles, missing intervals and return definitions; calculate rolling realized volatility and ATR separately.
- Phase 2: label compression, expansion and shock using trailing-only quantiles, fitted on training data; retain independent price-direction labels.
- Phase 3: compare baseline early/breakout/retest against volatility-conditioned variants; test shock cooldown and adaptive structural ATR buffer separately. Never widen a live stop merely because volatility rises.
- Phase 4: evaluate walk-forward calibration, net expectancy in R, tail loss, drawdown, fees, slippage and trade counts by regime and side; purge overlapping forecast horizons across splits. Compare 24/7 daily annualization (365) and intraday consistent scaling; avoid treating ATR as annualized volatility.
- Phase 5: paper-only shadow monitoring of regime drift, missing data and execution costs; promote only after independent validation.

Hypotheses: compression may improve breakout selectivity; persistence may favor continuation; extreme volatility may reduce entry quality without implying direction. Compare against identical unfiltered baselines, include rejected signals, and freeze thresholds before holdout. No strategy changes or performance claims.
