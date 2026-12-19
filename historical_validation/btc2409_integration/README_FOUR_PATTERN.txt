BTC2409 — additive four-pattern historical validation
======================================================
Extract the entire ZIP into a NEW folder. Keep your original BTC2409 intact.
Run the existing launcher:
  python -m streamlit run crypto_strategy_backtesting_parallel.py --server.port 8537

Setup > Research menu > Four-pattern historical validation.
Select your Binance BTCUSDT USD-M 1m or 5m candle CSV/ZIP file or folder.
Choose start/end dates (inclusive UTC), then Run four patterns.
Use complete consecutive historical archives, including earlier warmup candles.
The existing saved candle folder is used as the default when available.
The new page exports a comparison CSV and saves full reports separately under
Downloads/BTC_Research_Reports/four_pattern_validation. Every run is unique.
Only the four exact development shortlist configurations execute in this UI:
Bull Flag BF-L01; Bear Flag BEF-L01; Double Bottom DB-L01; Double Top DT-L01.
Separate starting balances of 10,000 USDT; no production deployment.
Engine from backtesting commit a4e15ee0092e1c9b20ab337585bf2740f52ed374.
All original BTC2409 files remain byte-for-byte identical except two additive
navigation edits and the corresponding existing navigation test update.
Frozen research engine source and settings are byte-for-byte identical.
Verified 17 menu routes, 33 legacy mappings, exact date/shortlist CLI routing,
saved-reference report rendering inputs and Python compilation. Prior engine
regression reproduced all four 2020–2022 results. The actual Streamlit browser
render and a fresh unseen raw candle run require local validation (Streamlit
is not installed in this execution environment).
No production or live trading modifications.
