# Phase 1 V1.28 — Blind Review Batch 02

**Date:** 2026-12-15. **Scope:** Phase 1 only. No recognition engine changes.

## Purpose
Extend Batch 01 (five 4H cases) to the 5m, 15m and 1H disagreement episodes that have available source OHLCV charts. Keep answers invisible to the reviewer.

## Inputs and reproducibility
- `V149_Structural_Episodes_Audit.zip` → `episode_audit/{5,15,60}_Q143_quality_episodes.csv`.
- `V148_20261215_032111_812617.zip` → `bars/{5,15,60}_Q143_quality.csv`.
- 14 new unique cases: five 5m, five 15m, four 1H.
- Case selection: opposing Dow direction first; then critical/high priority and duration. It is deliberately enriched, **not a prevalence-representative sample**.

## Output package
`BTC_Phase1_V128_Blind_Review_Batch02.zip` SHA256 `a9c63745b9767c71624b096da582fdc6ada64f4f803fe53165c50c9c0283c7bf`.

Contents:
1. `01_BLIND_REVIEW_BATCH02.html`: offline interactive chart-and-label tool, each chart showing at most 160 OHLC bars, **never any bar after the selected review close**. Uses only price and timestamp data, no model predictions.
2. `02_BLIND_LABELS_TEMPLATE.csv`: 14 blank labels, corresponding to Batch 01 fields.
3. `03_ENGINE_REFERENCE_KEEP_CLOSED.csv`: model states in a separate file for later scoring.
4. `README.txt`: review instructions, limitations and controls.

**Integrity verified** with ZIP CRC check and additional static scan that chart HTML does not include `engine_trend` or `hypothesis_NOT_truth` fields.

## Cases
| Case | UTC review close |
| --- | --- |
|5m-E589|2026-11-09 14:10|
|5m-E579|2026-11-08 07:05|
|5m-E621|2026-11-16 00:40|
|5m-E514|2026-10-31 16:05|
|5m-E599|2026-11-11 06:45|
|15m-E279|2026-12-08 18:15|
|15m-E231|2026-11-08 03:00|
|15m-E207|2026-10-31 21:15|
|15m-E179|2026-10-23 19:15|
|15m-E167|2026-10-18 01:45|
|60m-E078|2026-11-25 18:00|
|60m-E013|2026-09-14 03:00|
|60m-E081|2026-12-01 23:00|
|60m-E079|2026-11-27 15:00|

## Boundaries and next step
- Independent review is **not yet performed**; do not publish precision/recall/F1 or claim recognized states are correct.
- If 160 bars are insufficient to establish external context, label insufficient instead of inventing conclusions.
- Export case labels and conduct blinded engine comparisons, audit false/missed/delayed and confirmation-time handling.
- Add normal/non-disagreement cases before estimating overall accuracy.
- V1.24.5–V1.30 is the sole development workstream until independent validation and conditional freeze.
