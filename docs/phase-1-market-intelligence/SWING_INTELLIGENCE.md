# Adaptive Swing Intelligence — Research Specification

## Central principle
**One causal swing hierarchy** must supply confirmed pivots to Trend, Dow Theory, protected structure, and SMC. No downstream layer may silently maintain an incompatible authoritative pivot set.

## Pivot states
1. **Developing:** price extreme is still changing; may be displayed but must not be mistaken for confirmed history.
2. **Candidate:** a turning point is plausible based only on closed candles available so far.
3. **Confirmed:** a specified causal rule confirms the pivot on candle `t_confirm`; preserve both pivot timestamp and confirmation timestamp.
4. **Superseded or invalidated:** update only according to documented causal rules, with event history; do not retroactively rewrite decisions made before `t_confirm`.

## Required attributes
Stable swing ID; direction and scale (internal/external); pivot time/price; confirmation time; trigger and reason; preceding swing ID; volatility-normalized magnitude; duration; retracement ratio; protected structure relationship; quality/strength measurements; invalidation record; algorithm/config version.

## Candidate adaptive measurements (research proposals)
- Magnitude: `abs(end_price - start_price)`.
- Magnitude in ATR units: `magnitude / causal_reference_ATR`, where ATR uses only candles available at the event time.
- Duration: elapsed **closed candles** between endpoints.
- Retracement: corrective movement divided by preceding impulse magnitude, where denominator is positive.
- Efficiency: `abs(close_end - close_start) / sum(abs(close_i - close_(i-1)))` over the selected segment (avoid zero denominator).
- Confirmation delay: `confirm_bar_index - pivot_bar_index`.

No fixed dollar movement threshold or historical-date-specific retuning. Adaptivity is **a hypothesis to test**, not a guarantee that one configuration generalizes to all regimes.

## Mandatory tests
- Range shifts: changing volatility and price scale without arbitrary degradation.
- Nested pivots: every internal/external relationship is traceable.
- Causality: no future bars enter features, confirmation, or HTF data.
- Prefix invariance: earlier decisions at a cutoff remain the same when more candles are appended, except explicitly provisional UI states.
- Window invariance: overlapping selected dates yield identical classifications after deterministic common historical warm-up and identical inputs.
- Accuracy: independently labeled pivots, with false/missed/delayed counts and detection latency distribution.

## Open questions
What defines a significant swing? How are nested swings consolidated? How much detection delay is acceptable for 5m versus 4H? What counts as a newly confirmed opposing swing rather than repeated sampling of a persistent label? Record choices in EXPERIMENT_LOG.md.
