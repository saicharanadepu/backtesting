# V004 — isolated watch-mode exit experiments

Experimental checkpoint, not frozen. This 2×2 experiment isolates the two V003 watch-mode changes while keeping all V002 entry criteria, Supertrend settings, execution costs, position sizing, and baseline/adaptive exits unchanged.

| Watch variant | Target protection | Strictly extending one-hour targets |
|---|---|---|
| watch_control (V002) | No | No |
| watch_protection | Yes | No |
| watch_extension | No | Yes |
| watch_both (V003) | Yes | Yes |

Use the existing V001 engine and the original local replay archive:
```sh
pip install -r ../V001/requirements.txt
python replay.py --engine ../V001/engine.zip --replay ../V001/replay_data.zip --out results
python -m unittest -v test_protection
python analyze.py
```
The analyze script uses saved V001–V003 result folders beside V004. Raw historical input is excluded from Git.

## Watch net profit (USDT)
2020–2022 development sample; each candidate starts with a separate 10,000 USDT account.

| Candidate | V002 control | Protection only | Extension only | Both |
|---|---:|---:|---:|---:|
| Bull Flag | 2355.38 | 997.05 | 2163.52 | 1049.61 |
| Bear Flag | -90.65 | 220.17 | -90.65 | 220.17 |
| Double Bottom | -19.12 | 264.37 | 292.10 | 248.34 |

## Root cause
Bull Flag protection-only fell 1358.33 USDT relative to V002, versus 191.86 USDT for extension-only. Eight matched Bull Flag trades that reached their original V002 exit target instead exited through a tightened trail or next-open protection in the protection-only variant. On matched entry rows, P&L declined 1293.87 USDT; one original trade was absent (-236.89 USDT), and 16 newly eligible trades contributed 172.43 USDT. These reconcile to the total reduction, subject to rounding. Holding-time changes also alter later eligibility and compounded sizing. Do not interpret matched trade differences as isolated fill effects.

Bear Flag protection-only and both reproduced identical results; extension-only had no effect on this sample. Double Bottom watch improved with either change, but baseline remains materially more profitable than any watch variant (1602.54 USDT versus 292.10 USDT highest watch P&L).

12 regression comparisons reproduce V002/V003 trade rows; 45 summary rows reconcile to their underlying trades. See validation.txt.
The factorial comparison is development-sample evidence only, not independent historical validation or production approval. No strategy frozen. Drawdown is closed-trade equity, not portfolio mark-to-market.

Files: V004_comparison.xlsx, comparison.csv, factorial_effects.csv, annual.csv, watch_exit_diagnostics.csv, watch_trade_comparison.csv and results/.
