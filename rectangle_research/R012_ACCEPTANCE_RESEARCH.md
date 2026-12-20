# R012 breakout acceptance — development only (2020–2022)
Separate closed execution candle displacement-and-hold versus boundary retest-and-resumption, normalized by prior ATR and actual rectangle width; no fixed wait, frozen R008 lifecycle and Phase 1 direction. Require 2R remaining measured-move room at decision and fill; use same R009 fixed exit and hypothetical 5bps/side fee and 2bps/side slippage, nominal 100 USDT initial risk. Three independent model gates: textbook direction, + exact frozen Supertrend, + frozen volume/momentum/VWAP. The execution structural proxy is high/low confirmation, not real 5m swing intelligence or BOS/MSS.

| Model | Executed | Wins | Net USDT | PF |
|---|---:|---:|---:|---:|
| R011 first execution cross |21|4|-1227.10|0.482|
| R012 displacement acceptance |0|0|0| n/a |
| R012 retest textbook |6|1|-297.04|0.538|
| R012 retest + Supertrend |4|1|-32.89|0.913|
| R012 all frozen filters |0|0|0| n/a |

One displacement-acceptance signal was rejected at next-open execution by the risk/room gate. No mature trades. Four ST trades are insufficient to draw a reliable inference; the apparent improvement is not matched-trade evidence. Three synthetic acceptance/retest/invalidation tests passed; actual historical prefix through 2021-06-30 reproduced eight signals and eight closed trade records (including overlapping independent models). No profitability or cross-timeframe generalization established. Do not deploy/freeze.

Next: audit every first execution boundary cross, label sustained break / failed break / exhausted move, and compare *pre-cross* compression, relative volume, momentum and VWAP slope/distance plus structural direction; separate these features from extra confirmation delay. Use real execution-TF Phase 1 swing output if available. Test one feature at a time, with no lookahead, across development periods and additional timeframe pairs before unseen validation. Keep frozen Phase 1 unchanged.
