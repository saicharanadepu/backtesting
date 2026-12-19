# V1.49 — First executable Phase 1 audit (2026-12-15)

## Scope lock
Review the existing integrated Phase 1 V1.24.5–V1.30 code. No new trading features and no rewrite. Preserve the V1.48 master baseline.

## Exact inspected source
Local archive: `BTC_Master_V148_Integrated.zip`
SHA256: `e770cff6105f898b227b97851b816d0a9bda8c6c6cd003214cd6325e94134b39`
Archive root: `BTC_Phase3_02_Integrated/`.

## Code inspection — specific direct evidence
- `phase1245_unified.py` defines `unify(x, events, mss)`: arbitration of trend direction, protected structure, invalidation, reversal confirmation and break labels. Its behavior on independently labeled cases has not been validated.
- `phase125.py` defines `trend(x)`: stage classification includes beginning, recovery, exhaustion_candidate, pullback, pause, weakening, impulse and continuation, with directional strength/score.
- `phase126.py`: independent consolidation/range measurement.
- `phase127.py` explicitly imports `phase126.ranges` and defines `ranges(b,x,window=20,eff_limit=.25,cap=CAP)`. It handles `range_start`, `break_up`, `break_down`, `failed_break_reclaim`, `outside_persisted`, `range_expired`; **it does not implement original V1.27 multi-timeframe synchronization**.
- `timeframe135.py`: includes UTC minute-to-timeframe candle aggregation and `alignment(series)`; alignment compares timeframe series via forward-filled higher-timeframe classifications. The actual active Phase 1 call path and as-of closed-candle synchronization still need verification.
- `phase2_mtf_recognition.py`: separately contains MTF routing using `merge_asof`; do not count Phase 2 functionality as fulfillment of Phase 1 until architecture/wiring and independence are explicitly proven. Phase 2 is out of scope for development.
- `phase128.py` includes `structure`, `replay`, `score`; it cannot establish independent recognition accuracy without blind labels.
- `phase129.py` provides `visual_replay`, `chart`, and `viewer` functions.
- `phase130.py` defines `recognize`, `walk`, `replay`; `walk` compares expanding prefixes and raises on mismatches. It does not by itself test general unseen market-regime recognition.

## Executed verification
Command from the V1.48 archive root:
```bash
python -m pytest -q test_phase127.py test_phase130.py
```
Result: **2 passed in 2.58 seconds**. This certifies only the assertions in those two test files, not all seven requirements.

## Next concrete tasks
1. Trace actual active Phase 1 UI entrypoints and function call graph to decide whether and how `timeframe135.py` feeds authoritative Phase 1 structure.
2. Add **Phase-1-only** MTF sync tests: 15m vs 1h, 1h vs 4h, boundary timestamps, incomplete HTF close exclusion, missing/duplicate data, resampling consistency, deterministic replay, any valid evaluation dates.
3. If the existing Phase 1 pipeline cannot pass these tests, make minimal targeted fixes to that pipeline and record before/after behavior.
4. Build independent blinded event labels and compare Swing, Dow, trend, BOS/CHoCH/MSS and consolidation before any recognition accuracy claim.
5. Recheck original V1.24.5–V1.30 acceptance matrix; only freeze after all gates pass.

**Current assessment:** V1.24.5–V1.30 have significant implementations but are **not independently certified as complete**. No change to core recognition logic is justified from current evidence alone.
