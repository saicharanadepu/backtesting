# Project BTC · Strategy 01: Liquidity Sweep Reversal

[Project BTC roadmap](ROADMAP.md) · BTC 15m · Adaptive series · updated 2026-12-09

**Decision:** Keep Adaptive V3 fixed stop as the execution control. Keep V4 market-structure trailing as a BUY-side challenger only; V3 still leads on SELL in the matched test. No version is profitable, no configuration has been promoted, and Strategy 01 is not certified complete.

## Optimization history

BUY and SELL cells show closed trades / win rate / net R. A win is a trade with positive net R; R expresses returns in units of initial risk.

| Version | What changed | BUY | SELL | Total net R | Decision |
| --- | --- | --- | --- | ---: | --- |
| V1 | Original adaptive entry baseline | 299 / 33.78% / -118.04R | 296 / 25.68% / -144.11R | -262.15R | Archive as the historical benchmark, not a matched exit test. |
| V2 | Revised entry selection and thresholds | 70 / 35.71% / -11.20R | 31 / 29.03% / -9.14R | -20.34R | Smaller losses on both sides, but far fewer trades; retain for reference. |
| V3 | Removed duplicate and overlapping executions; kept fixed stops | 55 / 34.55% / -10.35R | 29 / 31.03% / -8.06R | -18.41R | Cleaner control. Total loss fell versus V2, but average net R per trade worsened from -0.201R to -0.219R. |
| V4 structure | Trailed behind market structure, keeping V3 entries fixed | 55 / 36.36% / -8.37R | 29 / 27.59% / -8.50R | -16.87R | Better than V3 overall by 1.54R and on BUY by 1.98R; worse on SELL by 0.44R. Keep as a BUY challenger, not a replacement. |
| V5 | Next adaptive entry/confirmation candidate | Not verified | Not verified | — | No comparable Adaptive V5 report verified. Do not substitute Geometry V5 results. |

The other matched V4 exits all underperformed V3 and are not retained as leading candidates: break-even (-23.20R), ATR (-21.55R), and progressive locking (-23.46R).

## Evidence and next test

- Replay scope: 2020-06-29 00:00 through 2021-01-01 00:00 UTC, end exclusive. Reconciled the Adaptive V1/V2 comparison CSV, the V2/V3 trade CSVs, and the four V4 trade CSVs and comparison CSV from the Dec 9 research export. The four V4 files match V3 on all 84 trade IDs, side, entry time and entry price. This reconciles exported results, not an independent rerun or out-of-sample validation.
- V4 isolates the exit change. It does not test whether earlier exits free slots for new trades. Do not interpret the lower net loss as a proven edge or generalize it to other periods or timeframes.
- Freeze V3 and the matched fixture; test structure trailing for BUY and keep the fixed-stop SELL control. Validate on a chronological holdout with fees and slippage, then replay the full candidate flow separately to measure any newly available entries. Record Adaptive V5 only after a comparable report is available. Keep this history current before advancing beyond the 15m stage.
