# Mandatory research workflow — 2026-12-11

GitHub is the source of truth. Record every code change, decision, test, failure, experiment and user-supplied report, including rejected results. Preserve originals and exact configurations. Use separate development branches; merge to master only after implementation, testing, fine-tuning, complete evidence and review. Never overwrite prior runs. Keep raw large datasets local.

## Sequential stages
1. Market structure (current): BTC, 15M execution, confirmed 1H direction, 4H context.
2. Market phases.
3. Pattern detection and significance.
4. Early/breakout/retest entry optimization independently.
5. Structural risk and targets.
6. Individual confirmations.
7. Combined optimization.
8. Unseen-data validation.

Do not advance until the current stage passes documented acceptance criteria. Stage 1 must verify confirmed swings, HH/HL/LH/LL, trend transitions, closed-candle timing, reproducibility and complete reports. Audit latest HTF code before changing it. Prior candidates remain exploratory; previous report reproduced only 3/6 baselines.

## Reports and weekly review
Store each supplied report with pattern, timeframe, version, run ID, data dates/fingerprint, code commit, exact parameters, test status, metrics, evidence, failures, decisions and next action. Mark missing evidence explicitly. Review weekly for deviations from protocol, overlooked issues, regressions, completed gates and next priorities. No new engine or stage while current gate is unresolved. No master merge performed by this policy commit.
