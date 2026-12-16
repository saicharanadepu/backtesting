@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || (pause & exit /b 1)
echo Starting BTC V1.76 sample > SAMPLE.log
if exist ".venv\Scripts\python.exe" goto ready
echo Setting up local Python environment...
py -3.12 -m venv .venv >> SAMPLE.log 2>&1
if errorlevel 1 python -m venv .venv >> SAMPLE.log 2>&1
if not exist ".venv\Scripts\python.exe" goto failed
:ready
set "PY=.venv\Scripts\python.exe"
"%PY%" -c "import pandas,numpy;assert pandas.__version__=='2.2.3' and numpy.__version__=='2.3.5'" >nul 2>&1
if not errorlevel 1 goto run
echo Installing pandas and numpy. First run needs internet.
"%PY%" -m pip install --disable-pip-version-check --only-binary=:all: pandas==2.2.3 numpy==2.3.5 >> SAMPLE.log 2>&1
if errorlevel 1 goto failed
:run
echo Choose three consecutive full months of BTCUSDT 1-minute candles from one market.
"%PY%" -u launch.py %*
if errorlevel 1 goto failed
goto done
:failed
echo Run failed. See SAMPLE.log for details. Use Python 3.12 64-bit.
start "" notepad.exe SAMPLE.log
:done
pause
popd
