# 2026-12-19 BTC research recovery checkpoint
Status: notes only; not a strategy freeze. Prior conversational metrics are unverified and must be reproduced. No exact optimized executable or trade records are claimed recovered here.

## Decisions
- Separate research branch from Developer; main and production untouched.
- Every experiment must commit executable source, exact parameters, commands, input provenance, trade records, metrics and changelog before proceeding. Keep rejected variants too.
- Maintain session notes and suggestion ledger. No raw historical candle data in Git.
- Reproduce 2020–2022 first; user will validate 2023–2025 later. Freeze only after historical validation and lookahead audit.

## Recovery ledger
| ID | Suggestion | Previously reported result (unverified) | Code status |
|---|---|---|---|
| E01 | HTF opposition filters | Bull 4H $1076.78 DD7.08%; DB 1H+4H $1575.49 DD5.55%; Bear original preferred | missing exact variant |
| E02 | Adaptive exits | Bull $2110.22 DD5.73%; Bear $569.78 DD3.13%; DB $969.36 DD5.55% | missing exact variant |
| E03 | Breakout quality: candle, close position, RVOL | Bull $2494 DD4.04%; Bear $708 DD3.13%; DB $813 DD2.99% | missing thresholds |
| E04 | 1H/4H support/resistance ATR distance | reported no effect | missing exact variant |
| E05 | Entry alternatives | Bull adaptive, Bear rejection retest, DB volume retest; DB rejection $637 DD1.92% | missing exact variant |
| E06 | Portfolio concurrency | $10k start, 1% risk, max 1: 135 trades $3339 DD4.72%; max 2: 157 trades $4445 DD4.95%; max 3 no reported gain | missing trade records and simulator |
| E07 | Full chronological signal replay | reported 320 candidates (224 Bull, 62 Bear, 34 DB) | shared capital and mark-to-market DD incomplete |
| E08 | Retracement and consolidation quality | not tested | pending |
| E09 | Liquidity and premium/discount location | not tested | pending |
| E10 | Independent BOS/CHoCH entry | not tested | pending |

## Acceptance
Each experiment must have a runnable command, source and configuration, deterministic results, fees/slippage assumptions, causal timestamp checks, and commit SHA. Portfolio requires shared capital and open-position drawdown. Never promote a reported result without reproducible evidence. This ledger is a partial reconstruction from conversation, not a complete transcript.
