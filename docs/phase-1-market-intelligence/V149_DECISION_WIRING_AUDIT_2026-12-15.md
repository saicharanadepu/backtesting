# Phase 1 V1.49 — MTF decision-wiring audit (December 15, 2026)

## Scope
Test-augmented **original integrated V1.48 baseline**, not a rewrite; original V1.27 multi-timeframe requirement. No recognition-rule changes.

## Proven active path
1. `phase146_ui.render` invokes `phase143.recognize` (or its replay path) for one timeframe independently.
2. It then invokes `challenger140.higher(q,tf,method,trends)` on the already computed `q`. Higher timeframes have been processed first, so their prior completed trend series are available.
3. `quality143.context` / `challenger142.context` annotate contextual alert agreement; `structure146.inspect` performs audit.
4. `timeframe135.alignment(trends)` is later written as a report. Neither this alignment report nor `challenger140.higher` rewrites `q.trend` or `q.decision_state`.

Thus the existing V1.48 Phase 1 pipeline includes **causal post-recognition HTF trend context** for alerts/reporting, but has not established that HTF full structure influences the **authoritative Swing → Dow → SMC decisions**. Do not conflate the two.

## Added tests
`test_phase1_mtf_decision_wiring_v149.py` covers:
- Last completed 1H state only at 15m closes
- No selected higher timeframe handling
- Contradictory higher trend annotation without overwriting authoritative local state
- Watch context changes without changing emitted watch-event observations
- Nearest completed HTF selection over a more distant 4H level

Command:
`python -m pytest -q test_phase1_mtf_decision_wiring_v149.py test_phase1_mtf_close_contract.py test_phase135.py test_phase127.py test_phase130.py`

**Result: 13 passed in 5.39 s.** These are software contract tests, **not independent market-recognition accuracy**.

## Downloadable reproducible baseline
`BTC_Phase1_V149_MTF_Decision_Audit.zip`: original V1.49 test-augmented full integrated master + new test + README, 780 ZIP entries, integrity verified.
SHA256 `99a2cbb84641095ab39c420fc9de9aee34d1b6e91ea049ada2851c0db894dfac`.

## Original Phase 1 V1.27 acceptance still open
Test **authoritative, timestamped, closed-candle HTF structural context** (swing/protected structure/trend/SMC) at every supported LTF close, distinguish local structure from HTF context, preserve prefix/window stability and prohibit future candle access. Do not change recognized trend merely to force agreement; conflicting internal/external contexts are legitimate. Compare with independent labeled examples before modifying the decision rules.

Continue Phase 1 V1.24.5–V1.30 only. No Phase 2 work or premature V1.30 freeze.
