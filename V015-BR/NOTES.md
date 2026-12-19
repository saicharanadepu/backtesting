# Bearish rectangle continuation research (V015–V018-BR)

Development-only BTCUSDT replay: 2020-01-01 through 2022-12-31 UTC; private archived Phase 1/2 report, same as prior patterns. The four shortlisted pattern engine and production are untouched.

## Phase handoffs
Saved patterns.csv contains 289 rectangle detections, 164 bearish pennants and 336 descending triangles inside the development window. Exact backward as-of joins of the archived Phase 1 snapshots (15/60/240m) matched all these detections, with zero mismatches. Rectangle candidates: 41 had bearish 1h/4h trend at detection. The 90 baseline, 200 inherited and 16 local-stop ledgers contained respectively 700, 1402 and 136 strategy-trade rows (trades repeat across configurations); zero entries had nonbearish 1h or 4h trend. Existing geometry uses rectangle range boundaries, confirmed pivots and existing fixed windows; no new geometry optimization. This is a saved-phase handoff audit, not a raw end-to-end rebuild or independent true-pattern label audit.

## Runs
* V015: 5 entry methods x 9 confirmations x 2 exits = 90 configurations. Original Double Top comparison-family logic applied to bearish rectangle detections. 18 positive, 72 negative. Best +165.66 USDT, 5 trades (60% wins, 0.9648% closed equity drawdown), ATR-normal breakdown; fixed 2R and adaptive_structure identical because no upgrades.
* V016: 40 inherited V002–V010 configuration identities x 5 entry models = 200 configurations, with rectangle-specific geometry for hourly watch/upgrade and inherited Bear Flag continuation regime and ATR bands. 24 positive, 166 negative, 10 zero. Best +195.39 USDT from a single trade (high ATR displacement with watch), not credible as a winner. Strict 1h bearish AND 4h bearish at entry.
* V017: 16 matched breakdown/retest comparisons. Isolate local invalidation stop: min(rectangle upper, max(rectangle lower, signal candle high)) + 0.25 ATR instead of rectangle upper + 0.25 ATR. 14 worse, 2 better; both improvements are duplicate exit-model outcomes. Keep original stop pending further evidence.
* V018: 16 matched comparisons. Isolate measured target = support - (resistance - support), rather than entry - 2R; retain original stop, entries, gates, fees, position sizing and exit variants. Every matched comparison improved, though fixed/adaptive pairs are duplicates (8 independently different entry/gate comparisons). ATR-normal breakdown improved +165.66 to +222.37 USDT, five trades, 80% win, 0.6505% closed-equity drawdown; adaptive confirmation retest improved -73.61 to +161.40 USDT, five trades. No candidate approved: tiny in-sample counts and many trials.

## Next
Check actual continuation context before the consolidation, separate high-quality breakouts from failed support breaks; test causal volume compression/expansion and regime-specific eligibility one change at a time. Evaluate measured move vs nearest confirmed hourly support, without retrospectively selecting targets. Do not force fixed filters or freeze the best development profit. Validate on later untouched years.

## Reproduce
Run scripts using Python with pandas/numpy; supply original private replay directory (including patterns.csv, price15.csv, price_5.csv, bars__{15,60,240}_Q143_quality.csv, issues.csv).
python replay_bearish_rectangle.py --replay PRIVATE_REPLAY --out NEW_V015
python replay_inherited_rectangle.py --engine-root EXTRACTED_FOUR_PATTERN_HISTORICAL_VALIDATION --replay PRIVATE_REPLAY --out NEW_V016
python replay_local_stop.py --replay PRIVATE_REPLAY --out NEW_V017
python replay_measured_target.py --replay PRIVATE_REPLAY --out NEW_V018

No production action. The archived raw data and generated trade ledgers stay local; aggregate results, code and comparison notes are published.

V018: all 102 repeated strategy-trade rows had bearish 1h and 4h context at entry.

## V019 — isolated entry-quality tests
80 executions, including 16 exact reproducibility controls and 64 new comparisons; 386 distinct experimental identities across V015–V019, 402 executions including V019 controls. All original strategy and Phase 1/2 rules preserved. Original measured-target control reproduced exactly.

* Prior trend: require bearish 1H state at formation start and a negative move during the immediately preceding interval of the same duration as the rectangle. Improved 2/16, worsened 14/16; maximum profit +65.77 with only one trade. Do not adopt universally.
* Volume: require formation median 5m volume <= preceding equal-duration median and breakdown volume >=1.2x median formation volume (inherited RVOL threshold). Improved 0/16, worsened 12/16, equal 4/16. Do not enforce universally.
* False-break rejection: direct breakdown waits for the next completed 5m candle to remain below support and close lower than the first breakdown, preserving strict HTF/confirmation at entry; retest rejects any close back above support and requires a bearish rejection candle. Improved 8/16, worsened 8/16. Retest +72.95 to +201.83 USDT (8 to 3 trades) with Supertrend, while ATR-normal breakdown +222.37 to +95.34 USDT. Pattern-specific challenger only; tiny sample.
* Combined all three: 0 trades across all 16 configurations. Reject combined blanket filter.
* 270 repeated trade-ledger rows for the 80 executions all passed strict bearish 1H/4H at entry. No new principle frozen; no production promotion.
* Run: python replay_entry_quality.py --replay PRIVATE_REPLAY --policy {control,prior_bearish,volume_expansion,false_break_rejection,combined} --out NEW_REPORT

## V023 — rectangle Phase-1 context sensitivity
Two 16-configuration matched experiments, retaining measured target and original stop.
* Isolated extension: keep every strict 1H/4H bearish opportunity; additionally permit 4H transitional/sideways only when its Dow is not bullish, and no conflict is present. Require bearish 1H. 6 better, 10 worse. ATR-normal breakdown +222.37 → +257.86 USDT, 5 → 10 trades, win rate 80% → 70%, closed equity drawdown 0.6505% unchanged. Candidate challenger only, tiny sample.
* Alternative: require nonopposed Dow and no 4H conflict even for existing bearish 4H states; 8 better, 8 worse. This is not an isolated relaxation because it also restricts prior bearish states, so classify as exploratory. Best same +257.86 USDT/10 trades.
* 32 new comparisons, 418 rectangle experimental identities and 434 executions including 16 control reruns. No freeze. Repeat using replay_context_relax.py or replay_context_relax_conflict_all.py.
