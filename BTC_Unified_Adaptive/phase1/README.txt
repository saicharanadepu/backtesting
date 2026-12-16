BTC V1.76 adaptive replay
Read evidence/agreement.csv first. Directional agreement excludes non-directional rows. No conflict includes them. consensus176 requires agreement and a known protected level held at the close. review176 separates candidates from unresolved cases. Trend and context_direction175 are original diagnostics. Use consensus176 for the new report only. No execution changes.
Momentum gates and swing thresholds are recalculated as candles close. Existing calibration constants, quantile levels and safety bounds remain. No fixed candle countdown for consensus. The 400-bar input minimum is a sample quality check. Four windows test replay stability only.
Run python verify.py then python check.py to repeat the included 15m/1h/4h test. historical_reclassification.csv applies the new comparison to saved 2020–21 signals only. review folder is prior V175 exploratory review with retrospective columns, never input to engine. No independent validation or freeze.
Windows runner exports price5 and price15 and all four signal files. Windows launcher not tested here.
BTC V1.76 local sample • Windows / Python 3.12 x64
Extract the whole ZIP into a short writable folder, e.g. C:\BTCsample. Double-click RUN_SAMPLE.cmd at the top level. First run installs pinned dependencies in .venv. No automatic uploads.
Select three consecutive complete monthly BTCUSDT futures 1-minute CSV or ZIP files together (Ctrl-click), or drag all three onto RUN_SAMPLE.cmd. One continuous CSV also works. Do not mix symbols, spot/futures or timeframes. All CSV members of selected ZIPs are read. Choose a small sample to limit memory.
First six columns in order: timestamp,open,high,low,close,volume. UTC minute OPEN times. Header optional. Epoch seconds, milliseconds, microseconds, nanoseconds or ISO text. Exact duplicates removed. Gaps and conflicting duplicates rejected. At least 400 complete 4h bars required.
Share only SEND_ME_*.zip from the extracted folder. Includes 15m OHLCV and signals, summary, counts, replay comparisons, issues, normalized input hash and dates. Raw one-minute files remain local. SAMPLE.log may contain local paths.
If possible select history never previously evaluated and state whether it was untouched. Otherwise the report is diagnostic only. No automatic Phase 1 certification. No trade execution.

V1.76 experimental replay only. See assessment175 and context_direction175 in bars CSV. Raw trend and conflict172 are preserved. Opposing minor trend with protected level held at close during a Dow conflict is a possible pullback. Other conflicts or guard breaches withhold direction. No detected opposition does not imply confirmation. No trading changes.
evidence contains Jan–Mar 2025 replay from supplied 15m closes with hourly and four-hour aggregation. Run python verify.py from this folder to reproduce. No 5m source in that sample. Historical CSV checks below reclassify existing outputs only.
bars__15_Q143_quality.csv {'pullback_candidate': 2272, 'unresolved_structure': 1855}
bars__240_Q143_quality.csv {'pullback_candidate': 176, 'unresolved_structure': 78}
bars__5_Q143_quality.csv {'pullback_candidate': 5773, 'unresolved_structure': 5069}
bars__60_Q143_quality.csv {'pullback_candidate': 809, 'unresolved_structure': 458}
