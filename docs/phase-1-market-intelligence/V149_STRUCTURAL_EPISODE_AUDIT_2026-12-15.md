# Phase 1 V1.49 — Unified Structural Disagreement Episode Audit
Date: 2026-12-15. Scope: original V1.24.5 validation. **No authoritative Swing/Trend/Dow/SMC recognition changes**.

## Actual source evidence
Replayed user `V148_20261215_032111_812617.zip` with the original `structure147.diagnose` and a new read-only episode grouper `structure149_episodes.py`. Episodes split when disagreement starts/stops or when trend/Dow/conflict type changes.

| Timeframe | All candles | Disagreeing candles | Episodes | Possible internal pullback | Dow transitional / sideways | Directional opposition requiring review | Protected-breach episodes |
|---|---:|---:|---:|---:|---:|---:|---:|
| 4H | 600 | 166 | 5 | 2 | 3 | 0 | 0 |
| 1H | 2400 | 588 | 20 | 6 | 14 | 0 | 0 |
| 15m | 9600 | 2453 | 80 | 27 | 50 | 3 | 0 |
| 5m | 28800 | 7647 | 258 | 89 | 162 | 7 | 0 |
| **Total** | **41400** | **10854** | **363** | **124** | **229** | **10** | **0** |

These episode categories are **unverified hypotheses** for manual blind review, not correct/false event labels. A protected breach of zero under the existing exported level condition does not certify correctness. Counts refer to episodes **within each timeframe**, so do not assume cross-timeframe independence.

## Executed tests
`python -m pytest -q test_structure149_episodes.py test_phase1_mtf_structure149.py test_phase1_mtf_decision_wiring_v149.py test_phase1_mtf_close_contract.py test_phase135.py test_phase127.py test_phase130.py`
**24 passed in 5.34 seconds**, including six new episode-grouper tests. Initial synthetic fixture omitted a `major_smc` column; corrected the test fixture, then passed all tests. No engine defect established.

## Artifacts
- Full code: `BTC_Phase1_V149_Structural_Episode_Audit.zip`, 787 entries; integrity verified; SHA256 `46dc37439da7879d1ed830d848440e0ccf9fce03083b12fd31196753ac383d3e`. Contains prior V1.49 full HTF context integration and new read-only episode grouper/test.
- Report: `V149_Structural_Episodes_Audit.zip`, 10 entries, integrity verified. Includes CSVs by timeframe for all audited candles, one-row-per-episode labels, plus summary.
- Existing V1.48 recognition rules are unchanged.

## Next Phase 1 action
Use exported episode start/end timestamps to conduct **blind independent chart review** of sample episodes covering pullback, transitional/sideways, and directional disagreement. Match candidate swing origins and confirmation timestamps, protected structure, major BOS/CHoCH/MSS. Define expected labels independently BEFORE seeing engine classifications, then calculate correct/false/missed/delayed events. Only then consider minimal fixes. No Phase 2 and no V1.30 freeze claim.
