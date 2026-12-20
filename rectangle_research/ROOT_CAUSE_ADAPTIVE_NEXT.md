# Rectangle entry root cause — R008 context/developing breakout

31 executions; 26 net losses, 5 net wins. Price-path diagnostic only, not live inputs.

- Median first 5m closing cross to actual 5m decision delay: 15 minutes (three execution bars); 12/31 greater than 15 minutes.
- Median entry penetration beyond rectangle: 35.6% of rectangle height. Losers 38.2%, winners 27.8%.
- Gross textbook measured target room at entry: median 1.60R; 19/31 under 2R, including 17/26 losing trades. Median losers 1.26R; winners 2.17R. This is an association in the development period and not a causal attribution of all losses.
- 18/26 losers did not achieve 0.5R on any closed candle strictly before the exit bar; 6/26 did reach >=1R. Close-only MFE deliberately excludes terminal bar because OHLC order is unknown; it is a conservative path statistic, not full intrabar MFE.
- Median price stop risk 40.2% of rectangle height (losers 47.0%; winners 36.5%). Round-trip assumed fees alone median 19.9% of nominal stop risk; slippage additional. Stop enlargement alone does not address price follow-through or remaining room.
- R009 measured-move plus frozen rules still negative, with only three breakout trades under all filters. Do not add filters indiscriminately or tune a threshold to these rejected examples.

Next candidate: causal execution-timeframe boundary-cross/reclaim inside an already detected rectangle before the next setup candle is confirmed. Compare with original setup-close confirmation, without retrospective selection of only successful setup breakouts. Use structural stop beyond confirmed micro level or failed boundary, normalized ATR buffer, measured-move remaining room/risk and costs/risk. Keep separate early, breakout, retest, fakeout models and 1h direction for 15m setups. Existing frozen volume, momentum, VWAP and Supertrend components remain unchanged and should be tested individually before combining. Add MFE/MAE and missed-move reports; no future outcome used in signal.

Cross-timeframe design requirement: the same causal engine consumes close-stamped setup, execution, direction and context streams; use price/ATR, rectangle height/ATR, normalized boundary penetration, relative volume, and realized cost/risk rather than BTC-dollar thresholds or fixed calendar duration. Proposed mappings (setup/execution/direction/context): 5m/1m/15m/1h; 15m/5m/1h/4h; 1h/15m/4h/1d; 4h/1h/1d/1w. Not yet implemented/validated across all timeframes. No per-timeframe threshold tuning without separate evidence. Preserve fixed inherited indicator formulas but validate each scale independently on chronological held-out periods before freezing.
