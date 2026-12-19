# Independent Validation and Robustness Protocol

## Data lineage
For every run save instrument and venue; timezone (UTC); timeframe and aggregation; source fingerprint; missing/duplicate/gap handling; selected window; history warm-up; version and config hash; output and chart/report artifact identifiers.

## Independent recognition labels
Reviewers label swing pivots, major/minor hierarchy, trend states, protected breaks, BOS, CHoCH, MSS and ranges **without viewing engine predictions**. Include 'ambiguous' where appropriate and publish adjudication rules. Maintain training/development, chronological validation and untouched holdout splits.

## Metrics
- Event precision, recall and F1 per concept and timeframe.
- Confusion matrix for structural regimes.
- Pivot price/time error, and confirmation/detection delay distributions.
- False positives, missed events, duplicates, delayed classifications.
- Contradiction count, window invariance, prefix invariance and look-ahead violations.
- Regime/timeframe breakdown and confidence intervals where supported.

## Required historical tests
Multiple unseen trend/range/high-volatility/low-volatility periods, using an unchanged frozen configuration on holdouts; replay with complete candle prefixes; compare overlapping user-selected windows with common warm-up; verify HTF closed candle alignment and deterministic repeated runs. Test periods older than available data are **not** covered automatically.

## Acceptance gates (provisional, not achieved)
Zero known look-ahead violations and zero confirmed-event repainting; zero contradictory authoritative classifications; numerical F1 and latency thresholds defined *before* validation, independently labeled and reported with sample sizes. Failure means adjust and revalidate; V1.54 freeze is conditional, not scheduled.
