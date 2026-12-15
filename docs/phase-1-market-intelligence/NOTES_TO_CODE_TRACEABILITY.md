# Phase 1 — Notes-to-Code Traceability and Completion Gate

**Date:** 2026-12-15  
**Scope lock:** Phase 1 ONLY until every acceptance gate is met. This is a requirements and traceability record, not a claim that market recognition is 100% accurate. Preserve the existing implementation. No Phase 2–6 development within this workstream.

## Governing objective
For every supported BTC OHLCV timeframe and arbitrary historical or future input window, give causal, reproducible, volatility-adaptive structural interpretations at each completed candle. The same code/configuration and sufficiently identical pre-window history must yield the same result on overlapping candles. If data are invalid or insufficient, return an explicit unresolved state rather than invent a trend.

## Requirements-to-existing-code inventory (file presence verified in user's integrated archive; behavior and correctness NOT yet certified)
| Requirement | Existing candidate implementation | Evidence remaining |
| --- | --- | --- |
| Adaptive major/minor/internal swings | `swing131.py` | Trace confirmation timestamps, hierarchy, thresholds, duplicates, delays |
| Trend direction and state | `phase1_trend.py` | Compare closed-bar trend output to independent labels; pullback vs reversal |
| Shared structural authority | `phase1245_unified.py` | Ensure Dow/SMC/trend read canonical swing events; resolve contradictory authoritative labels |
| Trend lifecycle / consolidation | `phase126.py`, `phase127.py` | Range vs trend pause, compression, breakout and failure labels |
| Dow Theory | `Strategies/dow_theory.py` plus Phase 1 outputs | HH/HL/LH/LL and hierarchy parity; this strategy file alone is NOT evidence of unified Phase 1 wiring |
| SMC | `Strategies/smc_advanced.py`, `Strategies/smc_alignment.py` plus Phase 1 outputs | BOS/CHoCH/MSS rule definitions and actual live pipeline wiring |
| Structural consistency | `structure146.py`, `test_structure146.py` | Repeat tests on novel data/window cutoffs |
| Disagreement diagnostics | `structure147.py` | Review opposing Dow/trend cases; diagnostic logic does not itself prove recognition accuracy |
| UI / exports | `research_download_ui.py` and existing Phase 1 UI modules | Browser test, chart replay and downloadable audit/report verification |
| Independent labels | Existing blind-review HTML workflow | Obtain blinded expert labels before calculating recognition precision/recall/F1 |

**Important:** These mappings are candidates from available filenames, not proof of call-path integration. Each line must be traced to its actual entry point, code function, input and output in a follow-up audit. Do not mark a requirement complete by filename alone.

## Theory and textbook alignment
- **Dow Theory:** Use documented swing highs/lows and trend confirmation as the conceptual foundation; distinguish primary versus secondary movements. Historical theory does *not* establish a universally optimal pivot algorithm.
- **Wilder volatility / ATR:** Treat ATR as a causal volatility normalization technique, not as a mathematically proven signal of turning-point accuracy.
- **Market structure / SMC:** Define BOS, CHoCH, MSS, protected points, displacement and wick/close rules explicitly. SMC labels vary among practitioners; avoid claiming universally proven textbook definitions.
- **Statistical evaluation:** Predeclare labels, tolerance windows, event matching, precision/recall/F1, detection latency and uncertainty; use unseen chronological holdouts.
- **Temporal causality:** A pivot may occur at bar p and be confirmed at bar q >= p; its recognition becomes available only at q. Higher-timeframe evidence may enter after that candle closes.

## Acceptance matrix
1. Exact notes-to-function mappings and version/config hashes recorded.
2. All applicable input interval / timestamp / gap checks pass; timeframe inferred only when identifiable.
3. Zero confirmed future information leakage and zero confirmed historical repainting in exhaustive replay on the tested datasets.
4. Zero internally contradictory *authoritative* trend states; internal/external disagreement explicitly represented as context.
5. Fixed-code and fixed-configuration overlapping-window comparisons pass with identical warm-up history.
6. Swing, Dow, trend, BOS, CHoCH, MSS, consolidation and MTF results are independently labeled and scored; missed, false and delayed recognitions are reported.
7. Pre-specified performance thresholds are met on unseen historical regimes and timeframes; no after-the-fact tuning on holdouts.
8. Chart, replay, CSV/HTML/ZIP report exports and previous regression tests pass in the integrated app.

**100% requirement clarification:** Require 100% compliance with deterministic invariants in the tested scope, while reporting *measured* market-recognition accuracy rather than claiming 100% prediction or interpretive correctness for all future data. A freeze is conditional on evidence, not a version number.

## Immediate V1.49 work
Perform **notes-to-code gap analysis first**, not a rewrite: trace the existing `swing131.py` -> trend/Dow/SMC consuming functions, run baseline regression against the same reference data, categorize each mismatch as implementation defect / theory ambiguity / data gap / delayed causal confirmation, patch only confirmed defects, and rerun all old/new tests. Keep V1.48 and V1.47 baselines intact.

## Evidence status
Previous research reports included internal consistency checks and disagreement counts, but no independently verified label accuracy is currently recorded in these notes. This document is a Phase 1 scope and verification contract; it does not certify Phase 1 completion.
