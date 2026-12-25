# Phase 1 V1.49 — MTF synchronization trace and first boundary tests

**Scope:** original V1.27 requirement; existing V1.48 code only. No recognition-rule changes. Date: December 15, 2026.

## Code path traced
- `timeframe135.py::bars(m,tf)`: aggregates continuous UTC one-minute open-stamped inputs; outputs **completed** TF candles labeled at closing timestamps only. For 1h/15m, incomplete buckets are excluded using exact source counts.
- `timeframe135.py::alignment(series)`: iterates low/high timeframe trend series for the same method; maps higher timeframe trend via `upper.reindex(trend.index,method='ffill')`. This is causally safe **only if** the upper series index contains actual completed-candle close timestamps and never ahead-labeled bars. No independent validation of every caller's timestamp semantics yet.
- `phase138.py::walk` and `phase135.py::walk`: use `aggregate` and expanding prefixes before a cutoff, checking nonrepainting of historical decisions.
- `phase146_ui.py` and other Phase 1 UIs call `alignment(trends)` to write alignment comparison diagnostics. **This is diagnostic reporting, not evidence that the higher timeframe trend drives authoritative lower timeframe decisions.**
- `phase127.py` is range refinement rather than original V1.27 MTF integration, as previously found. `phase2_mtf_recognition.py` is not counted toward Phase 1.

## Executed reproducible contract tests
Added `test_phase1_mtf_close_contract.py` with:
1. Incomplete 1h buckets excluded.
2. Higher trend cannot be seen by 15m closes earlier than the 1h bar's close.
3. Complete 1h aggregations invariant under appending future minute bars.
4. Date independence on alternative date, rejection of non-UTC and gaps.

Test command:
`python -m pytest -q test_phase1_mtf_close_contract.py test_phase135.py test_phase127.py test_phase130.py`

**Result: 8 passed.** First run had an incorrect expected count in the new test (7/6 vs actual correct 5/8), corrected and rerun. This was a test expectation error, **not a discovered engine defect**.

## Artifact
`BTC_Phase1_MTF_Validation_V149.zip`: copy of intact V1.48 integrated archive with the additional test file; ZIP integrity confirmed, 778 members, SHA-256 `5e8db42e31345348630df77dc98f085ea31a20c21a203817461064fae6c14997`. No model, recognition or UI modifications. This is a **test-augmented baseline**, not a fully implemented V1.27.
 
## Open questions / next test
1. Does any active Phase 1 method use HTF structural states in **decisions**, or only summarize alignment?
2. Test actual 15m-to-1h and 1h-to-4h authoritative decision pipeline with clock-edge cases and historical replay, including insufficient warm-up.
3. Build independent labels and evaluate real recognition correctness; do not mark V1.27 complete until complete HTF-close synchronization is integrated with the authoritative Phase 1 structure.
