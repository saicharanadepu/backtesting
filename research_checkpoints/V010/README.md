# V010 — ATR volatility-regime signal selection
Research only; no freeze. 90 V009 controls and 30 new experiments. Normalized SMA ATR14 (ATR/close) relative to preceding 24h median, on latest completed 15m and 1h bars. Five fixed experimental gates: low (<0.8), normal (0.8–1.25), high (>1.25), pattern-specific (flags 0.8–1.5, Double Bottom 0.5–1.25), and dual timeframe pattern band. Gate is applied at original signal detection before entry; existing direction, Supertrend, position sizing, entry/exit and trailing logic retained. BF and DB use V009 nonconflict parents; BEF uses the original baseline and EMA stack+momentum watch (no Phase 1 gate).

|Pattern|Previous best|Best new variant|New profit USDT|Trades|WR|PF|DD|
|---|---:|---|---:|---:|---:|---:|---:|
|BF|2940.54|atr_pattern_watch|2686.64|60|46.67%|1.81|5.92%|
|BEF|1108.37|atr_normal_baseline|645.22|26|57.69%|2.23|1.25%|
|DB|1762.31|atr_high_baseline|1125.11|11|90.91%|134.71|0.08%|

No new configuration beats prior best overall profits. DB high-volatility sample has just 11 trades, one small losing trade; PF and DD are unstable with such a small sample. BF high-volatility watch produces 1809.75 with 3.50% drawdown; dual watch raises WR to 52.94% but reduces profit and raises drawdown. BEF normal baseline reduces drawdown versus parent; low volatility only six trades, unreliable inference. BF pattern baseline improves upon its corresponding baseline parent but not strongest watch. All results same development sample, not independent validation. No live investment recommendation.

## Reproduce
```sh
pip install -r ../V001/requirements.txt
python replay.py --engine ../V001/engine.zip --replay /path/to/replay_data.zip --out results
python -m unittest -v test_atr_regime test_regime_filter test_ema_confirmation test_protection test_volatility_trail test_upgrade_qualification test_volume_confirmation
python analyze.py
python audit_atr_inputs.py --replay /path/to/replay_data.zip
```
90 exact controls; 120 total reconciliations; 28 helper tests; 524 independent signal-time dual ATR audits. Raw data remains local. 
