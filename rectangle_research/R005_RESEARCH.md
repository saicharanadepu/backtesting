# R005 adaptive rectangle research — development checkpoint

Input same user replay as R001 (BTCUSDT USD-M 15m, 2020–2022, with 2019-12-31 warmup). Uses verified origin export from frozen M138 swing engine. R001/R002 unchanged; no production actions.

R005 considers minor, micro, and combined confirmed pivots with source deduplication, real chronological origin anchors, normalized flatness (min 0.55 prior ATR, 18% width), alternating legs at least 70% width and actual midline close rotations. Checks all closes from first actual origin through confirmation. One active rectangle; after terminal lifecycle event, old anchors cannot be recycled. 32 confirmed-event storage cap (not fixed candle span), provisional research settings. Opposite sides at same origin are treated as ambiguous, rejecting that candidate stream until cleared from buffer. This may block otherwise valid later candidates; needs further investigation.

Run: python rectangle_r005.py REPORT_DIR SWING_ORIGINS.csv OUTPUT.csv
Generate verified origin export using export_swing_origins.py. Five unit tests passed (alternation, confirmation, sloping, duplicate, broken before confirmation). Real prefix truncated at 2021-06-30 produced 294 events exactly matching full replay events through cutoff.

|Year|Formations|Breakouts|False breakout events|Retests|Retest expired|
|---|---:|---:|---:|---:|---:|
|2020|69|42|32|27|10|
|2021|86|57|48|26|12|
|2022|95|60|53|34|8|
|Total|250|159|133|87|30|

Source: micro 218, minor 30, hybrid 2. Strict continuation IDs 20 (9 bull, 11 bear); all other lifecycle counts are not simulated trades. Of three previously visually valid legacy-only windows, R005 recovered B17 (micro), but not B05/B07 by their sampled cutoff. Both original R001 valid windows rediscovered; two R001 rejects also rediscovered, one rejected window suppressed.

Fresh model visual review: 12 R005 chart windows (four per year, seeds year+5, shuffle seed 505; excluded windows overlapping the earlier 24 chart review samples). Charts end at detection, no boundaries/algorithm labels shown. Recorded before revealing sample geometry: 4 valid, 4 reject, 4 ambiguous. See r005_blind_labels.csv. Small, subjective detector-conditioned sample, not verified ground truth and not comparable market-wide recall. R001's earlier sample was 2 valid, 3 reject, 1 ambiguous of 6. More detections do not yet demonstrate better precision. Several false cases still capture portions of directional swings despite aligned endpoints.

Decision: do not freeze R005. Investigate the context of the entire range (net drift normalized by width, multi-leg boundary acceptance, actual origin timing vs late confirmation) and the two missed cases without tuning to those specific dates. Prior research configurations remain intact. No trading P&L, no 2024/2025 or holdout use; entry/exit simulation pending recognition quality improvement.
