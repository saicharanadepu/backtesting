BTCUSDT V3 research prototype

1. In PowerShell:
   cd D:\Strategy\BTC_Research
   python -m pip install -r requirements.txt
2. Run:
   python engine_v3.py --data "C:\Users\Saich\Downloads\binance-public-data-master\binance-public-data-master\python\data\futures\um\daily\klines\BTCUSDT\1m\2020-01-01_2026-11-02" --trials 10
3. Increase to --trials 100, then 1000 if results are stable.
4. Run: python -m streamlit run dashboard_v3.py

Research limitations: Despite loading 1-minute data, this prototype aggregates to 15-minute bars for both signals and fills. Same-bar stop/target conflicts are resolved conservatively (stop first). Funding, margin tiers and liquidation not implemented. 2026 is intentionally untouched. Treat as research only.
