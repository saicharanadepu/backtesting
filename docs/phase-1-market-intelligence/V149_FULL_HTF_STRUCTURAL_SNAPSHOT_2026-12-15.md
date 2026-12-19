# V1.49 — Phase 1 full higher-timeframe structural snapshot audit

**Date:** 2026-12-15
**Scope:** Original Phase 1 V1.27 MTF closed-candle requirement. V1.48 recognition rules are preserved. **This is a read-only HTF evidence integration and verification step, not a claim V1.27 is complete.**

## Implementation
- New `phase1_mtf149.py`: `annotate(lower,tf,method,series)` projects only completed higher-timeframe state into lower-timeframe reports. Selects nearest higher timeframe; strict increasing UTC close-index validation. Each LTF row receives `htf149_tf`, `htf149_close`, `htf149_age_minutes`, `htf149_status`, and as-of fields for trend, Dow, HH/HL labels, major swing high/low prices and origins, protected level, major/minor SMC and MSS and range status. Before the first HTF close, state remains unavailable.
- `phase146_ui.py` stores a structural snapshot per higher timeframe and attaches these columns to each lower timeframe after the original single-timeframe recognition. Existing trend/context annotations remain; original Swing/Dow/SMC decisions are unchanged.
- Added `test_phase1_mtf_structure149.py` (five tests) and `verify_v149_report.py` reproducer; README included.
- Full packaged V1.49 app `BTC_Phase1_V149_Full_HTF_Structure_Audit.zip`, SHA256 `34aeea16a0e47078571f6d22571781b0eeca4c50d7517e3f339f4a65ae3d7eac`, 788 entries, ZIP integrity checked.

## Evidence
- `pytest test_phase1_mtf_structure149.py test_phase1_mtf_decision_wiring_v149.py test_phase1_mtf_close_contract.py test_phase135.py test_phase127.py test_phase130.py`: **18 passed**.
- `pytest test_ui147.py test_ui148.py`: **2 passed**, UI mock regressions.
- Actual user V1.48 ZIP `V148_20261215_032111_812617.zip` verification: 1H 2,400 rows (2,397 with prior 4H snapshot), 15m 9,600 rows (9,597 with prior 1H snapshot), 12,000 total. All HTF source closes <= LTF decision close, no leaked protected levels before first available HTF close. Current authoritative `trend`, `decision_state`, `major_smc`, `major_mss`, and `protected_level` unchanged.

## Still open before V1.27 and Phase 1 freeze
1. Cross-check upstream aggregation and warm-up for every allowed timeframe and month/week irregular boundaries; no claim of universal support.
2. Independently label MTF swing/structure conflicts; define an explicit policy whether HTF evidence may influence authoritative decisions or must remain separate cross-timeframe context. Do **not** force local 15m trend to equal 4H trend.
3. Verify long historical unseen windows and independent human labels for V1.28/1.29.
4. Verify full app runtime in a real Streamlit browser. Mock UI tests alone insufficient.
5. Review zero known look-ahead violations and confirmed-event repainting over the tested scope; do not claim 100% recognition accuracy.

## Next
Original V1.24.5 consistency audit: compare authoritative structural direction, Dow HH/HL/LH/LL, BOS/CHoCH/MSS and protected levels by **independent episodes**, not raw disagreeing candle count. Score blind-labeled cases and fix confirmed defects only. Keep Phase 1 focus.
