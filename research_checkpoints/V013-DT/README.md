# V013-DT — targeted 4H context sensitivity
Same development sample, no freeze. After V012-DT, test four existing breakdown configurations with 1h bearish mandatory, 4h bearish/transitional/sideways allowed only if 4h Dow is also nonbullish. No 4h explicitly bullish or 1h nonbearish shorts. Preserves V012-DT strict-direction results and parameters. This is an experimental alternative, not a change to the frozen engine.

|Configuration|Strict trades|Strict profit USDT|Modified trades|Modified profit USDT|Strict DD|Modified DD|
|---|---:|---:|---:|---:|---:|---:|
|Baseline|70|-559.43|94|-327.27|10.80%|11.38%|
|Regime nonconflict|39|349.27|70|341.62|4.40%|8.16%|
|Normal ATR|30|809.49|45|156.23|3.65%|5.65%|
|Dual ATR|33|832.47|54|77.86|3.44%|6.04%|

Decision: retain strict direction for the two leading ATR candidates in this development sample. Looser context added trades but materially reduced profitability and increased drawdown for both. No unseen proof. Baseline and nonconflict do not improve the shortlist. Do not infer strict 4h is universally optimal or a textbook requirement.

Reproduce:
```sh
python ../V012-DT/replay_versions.py --replay /path/to/unpacked/replay --out results --context-policy 1h_bearish_4h_nonopposed --shortlist
python ../V012-DT/validate.py --replay /path/to/unpacked/replay --out results --context-policy 1h_bearish_4h_nonopposed --shortlist
```
Comparison and 4 ledger reconciliations included. No raw candles committed.
