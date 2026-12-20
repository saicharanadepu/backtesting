# Development blind chart audit — 2020–2022

24 randomized OHLCV windows, six each: R001, R002-only (no overlapping R001 anchor interval), legacy-only (no overlapping R001/R002 anchor interval), and control windows (no overlap with any candidate interval). Two per stratum per year. Charts end at the sampled detection close or matched control close, omit candidate labels/boundaries, and use only candles within the window. Reviewer recorded labels before reading private_key.csv. Labels are one model's visual assessment, not independently verified human ground truth. Detection-based sampling and differing window durations prevent extrapolation to whole-market precision/recall.

Criteria: distinguish repeated independent nearly horizontal upper/lower reactions with internal rotation from directional or irregular consolidation. Labels: valid = visible rectangle at cutoff; reject = not a credible rectangle; ambiguous = uncertain; past_rectangle = credible earlier rectangle already broken by cutoff. No numerical scoring threshold retrofitted to these review labels.

| Sample | Valid | Reject | Ambiguous | Past rectangle |
|---|---:|---:|---:|---:|
| R001 | 2 | 3 | 1 | 0 |
| R002-only | 0 | 3 | 3 | 0 |
| Legacy-only | 3 | 0 | 1 | 2 |
| Control | 0 | 3 | 2 | 1 |

Three legacy-only windows had clear rectangles (B05, B07, B17); this is evidence of missed candidates, not a quantified recall rate. Two of these examples (B05, B07) have zero confirmed minor highs and one minor low in their windows, versus 2/1 and 4/4 micro highs/lows respectively. B17 has two minor highs and two minor lows, so the cause is not uniformly swing scale. R001 rejected examples B11/B12/B24 show descending or uneven swing structure. R002's larger count does not establish higher accuracy.

Reconstructed pivot origins using frozen momentum138.features and momentum138.swings, with prices and confirmation rows matched to the reported micro/minor/major high/low streams. R001 final pivot confirmation lag across 49 detections: median 75 minutes, max 660 minutes (delay from final actual swing origin to its confirmation, NOT independently labeled pattern-detection delay).

Decision: do not freeze R001/R002. Preserve both. Next candidate must consume actual pivot timestamps only after their recorded confirmation, use a normalized independent-reaction and horizontal-structure gate, and optionally use micro pivots in addition to minor pivots with deduplication. Re-audit new candidates on development-only data including fresh blind samples before 5m trade simulation. No historical P&L or holdout run yet.
