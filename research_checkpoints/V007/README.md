# V007 — VWAP, relative volume and momentum upgrade qualification

Experimental checkpoint, not frozen. Replayed all 14 V006 controls for each candidate. New watch variants use the V002 watch exit and structural trailing, without additional stop tightening or strict extension. Original pattern-specific entry, Supertrend, risk sizing and costs are retained.

Confirmation uses only complete candles available at the 5m bar open:
- VWAP: cumulative UTC-session 15m typical-price × volume divided by cumulative volume, with session assigned by candle opening time. Latest 15m close must be above VWAP for long and below for short. No same-session closed candle at midnight means reject. This is a candle VWAP proxy, not tick VWAP.
- RVOL: latest closed 1h volume divided by the median volume of the previous 20 complete hours; threshold 1.2. The current hour is excluded from denominator.
- Momentum: V006 1h close relative to EMA20 and 1h close three completed hours back.
- Test independently and in conjunction with momentum; all three also tested. Gates are applied to pending watch admission, promotion to 1h, and original target hold decision. Original pending invalidation unchanged.

Run:
```sh
pip install -r ../V001/requirements.txt
python replay.py --engine ../V001/engine.zip --replay ../V001/replay_data.zip --out results
python -m unittest -v test_protection test_volatility_trail test_upgrade_qualification test_volume_confirmation
python audit_volume_inputs.py --replay ../V001/replay_data.zip
python analyze.py
```
Replay archive supplied locally, raw candles not committed. Analyze uses sibling V001–V006 results.

## Watch-mode profit in USDT, 2020–2022 development sample
Separate 10,000 USDT per candidate.

| Candidate | V006 momentum | VWAP only | RVOL only | VWAP + mom | RVOL + mom | All three |
|---|---:|---:|---:|---:|---:|---:|
| Bull Flag | 2405.27 | 2355.38 | 1962.02 | 2405.27 | 1962.02 | 1962.02 |
| Bear Flag | 144.89 | -90.65 | 158.22 | 144.89 | 176.65 | 176.65 |
| Double Bottom | 283.75 | -19.12 | 359.24 | 283.75 | 359.24 | 359.24 |

VWAP alone exactly matches V002 net profit in all three candidates; combined VWAP + momentum exactly matches V006 momentum P&L. Event counts may change even with identical aggregate results, so no claim of identical internal decisions.

Bull Flag: RVOL degrades performance by 393.36 USDT vs V002 watch, and VWAP contributes no incremental profit beyond V006 momentum. Bear Flag: RVOL+momentum increases watch-mode P&L relative to V006 momentum, but V006 structure/adaptive watch and V002 baseline remain stronger by profit.

Double Bottom: RVOL-only gives the highest watch-mode P&L so far at 359.24 USDT (67 trades, 41.79% win, 1.10 profit factor, 5.34% closed-trade drawdown, five upgrades vs 13 control). 67 matched entry rows gain 233.75 USDT; four omitted original rows contributed -144.62 USDT, giving 378.37 USDT overall improvement including trade eligibility and compounding. V002 baseline still leads with 1602.54 USDT and 69.14% win rate.

42 exact V006 trade-row regressions and three filtered signal reports matched; 174 summary rows reconcile; 15 new qualification event count sets reconcile; 13 helper tests passed; 48 independent prefix checks of VWAP and RVOL passed. The latter does not independently establish upstream structure/geometry causality. No independent historical validation, no strategy freeze. DD is closed-trade equity, not portfolio mark-to-market.

Reports: V007_comparison.xlsx, comparison.csv, volume_effects.csv, annual.csv, watch_exit_diagnostics.csv, watch_trade_comparison.csv, results/, validation.txt, input_audit.txt.
