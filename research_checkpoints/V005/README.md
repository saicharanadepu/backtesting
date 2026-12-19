# V005 — volatility-adjusted trailing experiments

Experimental checkpoint. No strategy frozen. All six V004 controls are retained. Four new watch variants use the V002 upgrade rule and replace the V003 fixed target floor with a close-confirmed trailing rule after the original 15m structural target is touched in a continuing watch/upgraded position. The trail uses the most favorable closed 5m price since activation and the latest closed 15m ATR14; stops tighten only, never loosen, and changes are effective next bar. Original structural trailing remains active. Gaps can produce adverse fills.

Tested across all three candidate patterns:
- 0.75, 1.50, and 2.25 ATR15 buffers.
- Adaptive regime multiplier: clamp(1.5 × ATR15 / 96-bar trailing ATR15 median, 0.75, 2.25); minimum 24 observations, fallback 1.5.
- No strict extension change in the new variants; fixed protection and strict extension are preserved separately as V004 controls.

Run from V005:
```sh
pip install -r ../V001/requirements.txt
python replay.py --engine ../V001/engine.zip --replay ../V001/replay_data.zip --out results
python -m unittest -v test_protection test_volatility_trail
python analyze.py
```
Supply the replay ZIP locally. Analyze uses sibling V001–V004 result directories. Historical candle inputs excluded from Git.

## Net watch-mode profit (USDT), 2020–2022 development
Each candidate starts at 10,000 USDT.

| Candidate | V002 control | 0.75 ATR | 1.50 ATR | 2.25 ATR | Regime ATR |
|---|---:|---:|---:|---:|---:|
| Bull Flag | 2355.38 | 994.88 | 964.44 | 838.92 | 925.80 |
| Bear Flag | -90.65 | 187.89 | 219.03 | 236.37 | 146.20 |
| Double Bottom | -19.12 | 276.96 | 245.10 | 213.23 | 239.28 |

Bull Flag: all new trails underperform V002 watch. The strongest new variant (0.75 ATR) loses 1,360.51 USDT versus control. Matched entry rows lose 1,488.62 USDT; one original trade is absent (-236.89) and 17 newly eligible trades contribute 365.00 USDT. This comparison includes holding-time, trade eligibility and compounding effects.

Bear Flag: 2.25 ATR has the highest tested watch profit and lowest new-watch drawdown (4.72%) but only five trades activated the new trail. V002 baseline still returns 1,108.37 USDT with 53.49% win rate and 3.13% drawdown.

Double Bottom: 0.75 ATR is strongest among new watch variants, but just one trade activates the added trail. V004 strict-extension watch (292.10 USDT) and V002 baseline (1,602.54 USDT, 69.14% win rate) remain stronger by net profit.

75 summary rows reconcile to individual trade data. 18 original trade-row regressions and 3 signal rejection reports match V004. Seven unit tests passed. This is comparative in-sample research, not independent validation. Drawdown is closed-trade equity, not portfolio mark-to-market.

Reports: V005_comparison.xlsx, comparison.csv, volatility_effects.csv, annual.csv, watch_exit_diagnostics.csv, watch_trade_comparison.csv, results/, validation.txt.
