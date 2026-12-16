@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || (pause & exit /b 1)
echo Starting BTC modular PHASE12 > SAMPLE.log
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
echo Running research pipeline...
"%PY%" -u run.py 12 %*
if errorlevel 1 goto failed
echo Completed. Open results for the saved reports.
goto done
:failed
echo Failed. Check the output above and SAMPLE.log for installation issues.
:done
pause
popd
