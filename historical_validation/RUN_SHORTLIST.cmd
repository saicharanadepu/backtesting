@echo off
cd /d "%~dp0"
python run_historical.py %* --mode shortlist
pause
