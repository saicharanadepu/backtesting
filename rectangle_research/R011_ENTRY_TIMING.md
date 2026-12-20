# R011 earlier causal entry — 2020–2022 development

R008 RCA: 19/31 original breakout entries had <2R remaining measured target room, median cross-to-entry-decision delay 15 minutes, median penetration 35.6% of width; 18/26 losers had <0.5R favorable closed-candle move before exit. R010 adaptive+momentum reduced losses but did not fix this.

R011 uses known R008 rectangle candidate after confirmation and observes first execution-timeframe closing boundary cross with penetration >0.25 prior ATR. No future setup breakout required; if contemporaneous setup close fails/invalidates candidate, reject. Retain 1h alignment/nonopposed known 4h, optional 5m RVOL/momentum/VWAP, structural stop and measured target with gross 2R room required at signal and next-open fill. One attempt per rectangle/model. Same R009 execution/fees/risk and fixed exit to isolate entry. Core logic accepts close-stamped setup events and normalized execution bars; only BTC15m/5m adapter actually tested.

| Developing breakout | Trades | Wins | Net USDT | PF | Avg net/trade |
|---|---:|---:|---:|---:|---:|
| R009 textbook 15m breakout + 5m confirmation |12|2|-960.57|0.2842|-80.05|
| R011 first 5m cross + context |21|4|-1227.10|0.4820|-58.43|
| R011 first 5m cross + full filters |21|4|-1227.10|0.4820|-58.43|

All 23 selected signals coincidentally pass both context and full gates in this replay. Two rejected at fill due to insufficient reward/risk. No mature trades. Ten of 21 R011 trades never had a 15m closing breakout, ten preceded it and one was on the same close. Only two executed rectangle IDs overlap R009 and R011; median 15 min earlier, both pairs negative, so comparisons are not matched-trade evidence. Earlier entry reduces average loss but increases absolute loss and false break exposure. No profitability demonstrated.

Three unit tests: no future breakout required, direction gate, contemporaneous invalidation. Real prefix up to 2021-06-30 reproduces 20 signal records and 20 prior closed trades across both models.

Next: candidate 5m break acceptance using causal hold/reclaim, displacement relative to prior ATR and structural confirmation (not merely speed); separate retest path. Compare these on development data without retuning frozen rules, and verify generic engine against additional timeframe data before unseen testing. Do not freeze or deploy.
