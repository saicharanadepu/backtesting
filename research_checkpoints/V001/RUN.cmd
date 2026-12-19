@echo off
cd /d "%~dp0"
python replay.py --engine engine.zip --replay replay_data.zip --out results
pause
