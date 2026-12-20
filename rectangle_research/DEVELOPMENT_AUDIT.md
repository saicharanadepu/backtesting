# R001–R004 development audit (2020–2022)

Replayed the same frozen Phase 1 report for all four candidates; no change to the original R001. See sensitivity_2020_2022.csv and development_audit.py. These are development-only screen counts, not profitability.

- Baseline R001: 49 confirmed formations; 30 close breakouts; 5 strict continuation classifications.
- R002: change only flatness tolerance from 0.55 to 0.75 prior ATR; 99 formations, 62 close breakouts, 12 strict continuation classifications. With prior 15m transitional/sideways allowed but original 1h and 4h checks unchanged, 22 qualifying breakouts.
- R003: lower only width minimum from 2.0 to 1.5 ATR; identical counts to R001.
- R004: combine both changes; identical counts to R002. No evidence justifying the lower minimum in this dataset.
- R001 neutral 15m challenger: 10 eligible breakouts rather than 5. The current 1h directional gate and no opposing 4h trend gate remain in force.
- R002 retests: 30; failed-after-close-break 17; direct wick-sweep events 37; retest expiry 15. These are lifecycle counts, not trade outcome or win rate.
- Legacy geometry report emitted 289 bullish and identical 289 bearish rectangle candidates, plus 289 horizontal-channel records. Only 17/49 R001 anchor-confirmation intervals temporally overlap any bullish legacy geometry candidate; 30/289 legacy candidates overlap a R001 anchor-confirmation interval. This is diagnostic, not precision/recall, because neither detector is ground truth and timing definitions differ.
- Inspected six chronological evenly spaced R001 candle charts spanning 2020–2022. Several contain irregular internal legs and incomplete boundary touches. Confirmation time is later than pivot time, and chart evidence remains insufficient for textbook classification. Do not select R002 purely for frequency.

Recommendation: keep R001 unchanged, retain R002 and the neutral-15m filter as separate research challengers. Verify actual pivot positions using a separate causal export of pivot origins, review independently labeled rectangles including old-only samples, then run 5m entry and exit replay. No validation dates or holdout consumed, no production changes.
