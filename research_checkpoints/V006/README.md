# V006 — market-structure and momentum-qualified one-hour upgrades

Experimental checkpoint, not frozen. V002 candidate-specific entries, 15m Supertrend filter, sizing, costs, structural trailing, and exit logic are unchanged in all new experiments. All ten V005 controls were replayed. No extra fixed or volatility-based stop tightening in new variants.

Gate evidence is aligned to closed timestamps known by each 5m bar open. Structure: 1h trend and Dow direction plus 4h trend all align with the candidate side. Momentum: latest closed 1h close is above both EMA20 and the close three completed hourly bars earlier for long; below both for short. Missing/neutral selected evidence fails. Evaluate on watch admission, upgrade qualification and the original target hold decision; original pending invalidation remains unchanged. Confirmed-only does not allow an unconfirmed pending watch, but still accepts a qualified upgrade before the ordinary target.

Run:
```sh
pip install -r ../V001/requirements.txt
python replay.py --engine ../V001/engine.zip --replay ../V001/replay_data.zip --out results
python -m unittest -v test_protection test_volatility_trail test_upgrade_qualification
python analyze.py
```
Replay archive must be supplied locally. Analyze reads saved V001–V005 result folders beside V006. Raw data excluded from Git.

## 2020–2022 watch-mode net profit (USDT)
Separate 10,000 USDT starting accounts.

| Candidate | V002 watch | Structure | Momentum | Both | Confirmed only |
|---|---:|---:|---:|---:|---:|
| Bull Flag | 2355.38 | 1744.81 | 2405.27 | 1792.23 | 1792.23 |
| Bear Flag | -90.65 | 337.89 | 144.89 | 337.89 | 337.89 |
| Double Bottom | -19.12 | -224.85 | 283.75 | 71.78 | 71.78 |

Bull Flag momentum-only new sample high, +49.88 USDT versus V002 watch; all 76 entry IDs/times matched control, 2 upgrade events blocked and 34 upgrades executed. Win rate and drawdown unchanged (42.11%, 8.32%). The gain is small and in-sample; no independent proof.

Bear Flag structure-only/both/confirmed-only blocked all upgrades and reproduced adaptive profit (337.89 USDT). This is not evidence of profitable one-hour upgrades. V002 baseline retains highest reported P&L (1108.37 USDT) and 3.13% closed-trade drawdown.

Double Bottom momentum-only improved over V002 watch, but V004 extension-only watch (292.10 USDT) and V002 baseline (1602.54 USDT, 69.14% win) remain stronger by sample net profit. Structure-only loses money.

30 V005 trade-row regressions and three rejected-signal reports matched. 117 summary rows reconcile to trade reports. 12 new gate event count sets reconcile, and ten helper tests passed. Upstream phase structure and geometry are not independently audited here; development sample repeated, no out-of-sample validation. No strategy freeze.

Reports: V006_comparison.xlsx, comparison.csv, qualification_effects.csv, annual.csv, watch_exit_diagnostics.csv, watch_trade_comparison.csv, results/, validation.txt.
