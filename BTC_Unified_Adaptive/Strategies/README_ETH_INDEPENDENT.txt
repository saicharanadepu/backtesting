BTC strategy engine: remove cross-asset ETH dependency

Changes:
- Removed automatic ETH/BTC peer-candle downloads from BTC reversal dashboard and scheduled SMC monitor.
- Removed peer-series parameters from detect(), detect_dow(), and scan().
- Removed peer-history validation and peer handoff from backtesting_lab/runner.py.
- Marked DOW09 (intermarket confirmation) as planned/inactive because its definition inherently requires another asset.
- DOW01-DOW08 and DOW10 remain available; DOW06 continues to use same-asset higher-timeframe confirmation.
- ETH remains a supported asset that can be scanned independently; it is no longer required for BTC.

Install:
1. Back up your existing project files.
2. Copy the files/folders in this patch over the matching files in your project.
3. Keep your existing backtesting_lab/context.py and other project dependencies.
4. Restart Streamlit and rerun one configuration (DOW01) first.

Validation:
- Python AST syntax validation passed for all included .py files.
- Runtime import test could not be run in this build environment because Streamlit is not installed here.
- No production deployment or GitHub push was performed.
