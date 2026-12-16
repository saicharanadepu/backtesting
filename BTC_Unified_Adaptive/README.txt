BTC Research Studio | Phase 1 V1.76 engineering freeze + experimental adaptive Phase 2
Extract to a NEW writable folder and double-click run.bat. Python 3.12 x64 and internet for first install.
One dashboard. Phases opens Phase 1 + 2 by default. Select the included sample or local 1m candles.
Click Run selected. Phase 3 only runs when selected, or with All phases / Demo all phases.
Setup, Results and Reports retain legacy workflows. Use Phases for adaptive research.
RUN_PHASE12.cmd selects raw local data. python run.py sample12 uses included Jan-Mar 2025 sample.
Run 1, 2, 3 independently using RUN_PHASE1.cmd, RUN_PHASE2.cmd, RUN_PHASE3.cmd.
Phase 2 consumes the latest successful Phase 1 report. Phase 3 consumes matching Phase 2 outputs.
Keep results/ intact. Sample runs change latest pointers. Labels live under each results/phase2_*/labels.
Select consecutive 1-minute UTC open BTCUSDT futures CSV or ZIP files with timestamp,open,high,low,close,volume.
At least 400 complete 4-hour bars. No mixed intervals. 15m pattern recognition with closed 1h and 4h diagnostics.
Phase 1 is hash checked before stages 1 and 2. Run python check_freeze.py after extraction.
Stage 2 uses confirmed micro, minor and major pivots. Variable spans use swing counts and prices.
ATR(14), shape ratios, minimum height of one ATR, pivot counts and range-share rule are experimental constants.
Phase 1 prior major or minor trend is evaluated before the first anchor. Continuations can also qualify with
15m and 1h support at detection. Range activity includes pauses, compression and pending breaks.
patterns.csv retains rejected candidates, reasons and context. eligible means immediate setup.
setups.csv also includes closes outside watched formation extremes. The latest watch replaces an older
watch of the same type, direction and scale. Equal levels remain references. Setups are not orders.
Phase 3 uses immediate eligible flags and double tops only, legacy experimental phase301 simulator.
Frozen strategy parity and full independent market validation remain pending. No live trades.
Pattern review: label every final anchor per class on each reviewed UTC day before revealing detections.
Complete negative days too. Use independent reviewers on unseen data. Exact same final candle and class
match once. Extra detections include duplicates. Delay runs from anchor close to recognition or setup.
No side or first-anchor agreement is scored. Pending observations at dataset end may be censored.
Verification/adaptive includes actual sample CSVs. pilot.jpg and pilot.csv are a limited assistant visual
spot check on three days, one prominent Double Top selected per day. Extra candidates are unadjudicated.
No independent ground truth or overall accuracy estimate. Legacy verification is from the previous build.
python test_prefix.py compares first 25/50/75 percent against the latest Phase 2 run using saved Phase 1.
Windows batch launch and all legacy UI variants have not been independently exercised.
