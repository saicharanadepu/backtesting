@echo off
cd /d "%~dp0"
python replay.py --engine ../V001/engine.zip --replay ../V001/replay_data.zip --out results
pause
