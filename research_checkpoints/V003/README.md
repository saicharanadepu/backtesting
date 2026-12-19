# V003 — watch-mode target protection

Experimental checkpoint, not frozen. V002 entry filters and baseline/adaptive exits are unchanged.
For watch mode only, after the original 15-minute structural target is touched in a continuing watch/upgraded position, tighten the stop to the original target less (long) or plus (short) 0.25 of the 15-minute ATR carried on the completed 5-minute bar. The new stop applies to the next bar. If the triggering close has already crossed the protection level, exit on the next open instead. A gap may produce a worse fill. A one-hour upgrade must strictly extend the active target rather than reduce it.

Run from this directory:
```sh
pip install -r ../V001/requirements.txt
python replay.py --engine ../V001/engine.zip --replay ../V001/replay_data.zip --out results
python -m unittest -v test_protection
```
Supply the original replay archive locally. Raw candles are not committed. No new engine/model freeze.

## Results: 2020–2022 development sample
Separate 10,000 USDT starting accounts, not a combined portfolio. V003 watch-mode results vs V002:

| Candidate | V002 profit | V003 profit | V002 win rate | V003 win rate | V003 DD |
|---|---:|---:|---:|---:|---:|
| BF-L01 | 2355.38 | 1049.61 | 42.11% | 42.86% | 8.30% |
| BEF-L01 | -90.65 | 220.17 | 42.86% | 44.44% | 5.97% |
| DB-L01 | -19.12 | 248.34 | 40.85% | 39.71% | 5.34% |

Bull Flag watch profit fell, while Bear Flag and Double Bottom watch profit became positive. Baseline and adaptive runs reproduced V002 exactly; not all watch changes are improvements. The 26 positions on which the extra stop was armed had positive aggregate P&L, but this is not an isolated causal comparison; the stricter upgrade requirement also changed trade holding periods and subsequent eligible trades. Do not select or freeze the strategy based on this sample. Drawdown is closed-trade equity, not mark-to-market; independent chronological validation remains required.

Reports: comparison.csv, V003_comparison.xlsx, annual.csv, watch_exit_diagnostics.csv, watch_trade_comparison.csv, results/ and validation.txt.
