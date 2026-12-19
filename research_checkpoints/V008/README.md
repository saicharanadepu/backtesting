# V008 — Hourly EMA confirmation (research only)
Replays V007's 57 controls and 15 new variants (three candidates × five EMA gates). EMA20/50/200 use completed hourly closes and full warm-up. Directional single EMA, EMA stack, and stack-plus-momentum gate pending watch admission, confirmed upgrade, and initial target hold; initial entries and other management remain V002 watch logic. No candidate is frozen.
 
## Results (net USDT, separate 10,000 USDT accounts)
|Pattern|V002 watch|EMA20|EMA50|EMA200|Stack|Stack+momentum|
|---|---:|---:|---:|---:|---:|---:|
|Bull Flag|2355.38|2355.38|2355.38|2355.38|2355.38|2405.27|
|Bear Flag|-90.65|-90.65|-90.65|-90.65|-190.49|42.68|
|Double Bottom|-19.12|-19.12|-19.12|-19.12|283.48|595.54|

Double Bottom's best watch result improves on V007 RVOL watch (359.24); its baseline (1602.54) remains stronger. Bull Flag ties V006 momentum, Bear Flag baseline (1108.37) remains stronger. These are same-sample 2020–2022 research results, not independent validation. Annual concentration, drawdown and losing streaks are documented in risk_diagnostics.csv and the workbook. No raw candles are committed.

## Reproduce
From this folder, supply the original local replay archive and engine:
```sh
pip install -r ../V001/requirements.txt
python replay.py --engine ../V001/engine.zip --replay /path/to/replay_data.zip --out results
python -m unittest -v test_protection test_volatility_trail test_upgrade_qualification test_volume_confirmation test_ema_confirmation
python audit_ema_inputs.py --replay /path/to/replay_data.zip
python analyze.py
```
See validation.txt, input_audit.txt and test.log for checks.
