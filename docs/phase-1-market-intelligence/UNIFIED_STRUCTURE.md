# Unified Trend, Dow Theory, and SMC

## Shared event pipeline
Causal closed candles → adaptive pivot candidates → confirmed swing hierarchy → Dow swing relations → protected structure → break evidence → unified structural state → multi-timeframe context.

## Trend interpretation
- Bullish structure: meaningful HH/HL progression on the specified scale.
- Bearish structure: meaningful LH/LL progression.
- Pullback: internal opposing movement while the external protected structure remains valid.
- Transition: meaningful external invalidation or unresolved structural shift; **do not force a reversal label prematurely**.
- Consolidation: bounded movement lacking sustained directional progress.
- Reversal: requires explicit, consistent causal confirmation rules.

## SMC event definitions must be versioned
BOS, CHoCH, and MSS are not universally standardized. Before implementation, define: chosen structural scale; whether close or wick qualifies; protected reference point; displacement requirement and threshold; confirmation and expiry; duplicate-event suppression; invalidation behavior. Count only newly confirmed independent swings, not repeated labels on every candle.

## Authority and disagreement
Each candle should expose exactly one *authoritative* external structural state (`bullish`, `bearish`, `range`, `transition`, or `unresolved`). Separate fields may describe internal/Dow/SMC perspectives without automatically overriding the external state. All disagreement records need root-cause identifiers, evidence and timestamps.

## Lifecycle
Beginning → impulse → pullback → recovery → continuation; weakening/exhaustion are **evidence-scored warnings**, not guaranteed advance prediction.

## Multi-timeframe
Only completed higher-timeframe candles are allowed to inform lower-timeframe decisions. Record higher-timeframe candle-close used, context age and deterministic hierarchy.
