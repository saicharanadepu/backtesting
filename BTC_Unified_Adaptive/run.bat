@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || (pause & exit /b 1)
echo Starting BTC modular ALL > SAMPLE.log
if exist ".venv\Scripts\python.exe" goto ready
echo Setting up local Python environment...
py -3.12 -m venv .venv >> SAMPLE.log 2>&1
if errorlevel 1 python -m venv .venv >> SAMPLE.log 2>&1
if not exist ".venv\Scripts\python.exe" goto failed
:ready
set "PY=.venv\Scripts\python.exe"
"%PY%" -c "import streamlit,pyarrow,plotly,requests,pandas,numpy;assert pandas.__version__=='2.2.3' and numpy.__version__=='2.3.5'" >nul 2>&1
if not errorlevel 1 goto dashboard
echo Installing dashboard packages...
"%PY%" -m pip install -r requirements.txt
if errorlevel 1 goto failed
:dashboard
"%PY%" -m streamlit run crypto_strategy_backtesting_parallel.py --server.address localhost
if errorlevel 1 goto failed
popd
exit /b 0
:failed
echo Start failed. Check messages above and SAMPLE.log. Use Python 3.12 x64.
pause
popd
exit /b 1
