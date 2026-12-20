# R006/R007 whole-range validation — development research

Same verified 2020–2022 BTCUSDT USD-M 15m replay and frozen swing-origin export as R005; no holdout or production changes.

R006 retains R005 gates plus normalized full-range regression displacement <=0.50 rectangle width; absolute difference between first/last third median closes <=0.35 width; at least 20% of closes in each half; longest pivot leg <=60% of total pivot-origin span. The thirds divide actual pattern length, not a fixed candle count. R007 changes only minimum alternating anchor count from two touches per side to three. These are provisional development settings informed by prior development charts, not textbook-mandated constants.

| Variant | Formations | Closing breakouts | False breakout events | Retests | Retest expired | Strict continuation |
|---|---:|---:|---:|---:|---:|---:|
| R005 | 250 | 159 | 133 | 87 | 30 | 20 |
| R006 | 202 | 130 | 109 | 70 | 23 | 17 |
| R007 | 5 | 5 | 0 | 3 | 2 | 1 |

Reviewed 12 fresh R006 charts (4 per year, exclude overlapping prior R001/R002 and R005 review windows, seed year+6, shuffled seed 606), and all 5 R007 charts. No detector boundaries shown during review; same single-model reviewer and criteria as prior audits. Labels entered before revealing bounds:
- R006: 5 valid, 6 reject, 1 ambiguous.
- R007: 4 valid, 0 reject, 1 ambiguous.
- Prior R005 12-chart sample: 4 valid, 4 reject, 4 ambiguous.

Not independently human-verified, samples differ and are not representative of entire market. R006 does not demonstrate a material accuracy improvement; R007 has a promising but tiny sample and is over-restrictive for frequency. Five detections do not establish a profitability or false-positive rate. One strict continuation classification in three years is insufficient for meaningful execution inference.

Next: preserve the existing candidates, stop tuning global thresholds to the few reviewed examples. Test a two-stage rectangle lifecycle: establish a candidate with two independently rotating reactions per boundary, then allow further confirmed contacts with the same frozen zones to mature the setup, without requiring six consecutive extrema or changing established levels. Compare recognition and maturity timing; separate early and mature entries only as research candidates. Actual 5m trades, risk/fees and unseen validation are not implemented by this module.

Usage: python rectangle_r006.py REPORT_DIR ORIGINS_CSV OUTPUT_CSV [--touches 2|3]. Eight synthetic unit tests passed.

Historical prefix test through 2021-06-30: R006 237 events and R007 12 events exactly matched the full replay.
