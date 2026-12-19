# V009 — Phase 1 regime-based selection
Research only. No strategy freeze. Three signal-time regime gates on completed 1h/4h Phase 1 data, each tested using baseline and the previously strongest watch variant. Existing 15m/5m entry logic and Supertrend confirmation, direction (Bull Flag/Double Bottom long, Bear Flag short), risk and costs unchanged. Filters are experimental rules, not an independent verification of upstream Phase 1 outputs.

|Pattern|Previous strongest|Best new|New net USDT|Win rate|PF|DD|
|---|---|---|---:|---:|---:|---:|
|Bull Flag|watch_momentum|regime_nonconflict_watch (direction ties)|2940.54|45.59%|1.78|6.73%|
|Bear Flag|baseline|regime_nonconflict_baseline (direction ties)|401.85|46.67%|1.52|3.13%|
|Double Bottom|baseline|regime_nonconflict_baseline (direction ties)|1762.31|70.13%|1.71|4.56%|

Bull Flag net P&L rises by 535.27 vs previous watch result and is positive in all three entry years (2586.15, 10.67, 343.72). Double Bottom baseline improves by 159.77 but 2022 stays negative (-378.33). Bear Flag rejects 36 additional signals and loses 706.52 vs previous baseline. Do not infer that the filter is universally useful. Direction and nonconflict produced identical trades in this sample, not independent evidence. The baseline retains its original timeout behavior while watch variants use adaptive targets without fixed timeout. All results are same development-sample, not out-of-sample.

## Run
```sh
pip install -r ../V001/requirements.txt
python replay.py --engine ../V001/engine.zip --replay /path/to/replay_data.zip --out results
python -m unittest -v test_regime_filter test_ema_confirmation test_protection test_volatility_trail test_upgrade_qualification test_volume_confirmation
python analyze.py
python audit_regime_inputs.py --replay /path/to/replay_data.zip
```
72 original controls reproduced; 18 experiments; 22 unit tests; 524 signal-time alignment checks. See comparison workbook, CSVs, trade files, regime decisions and validation logs. No raw data committed.
