# BTC research log
- 1.13: provisional structure baseline, independent accuracy unknown.
- 2.06: 39 patterns, 41 models; geometry baseline.
- 2.07: combined context; restrictive routing.
- 2.08: aggressive range thresholds rejected; WATCH introduced.
- 2.09: restored regime, MTF routing, generic envelope lifecycle. Preserve baseline.
- 2.10: experimental Phase 1 confirmed pivot necklines and trendlines, prior direction, overlap flags, separate retrospective outcomes. Existing detections unchanged; unsupported boundary types explicitly marked. No trading. Pending independent labels, structural prefix checks, all-pattern geometry redesign, local/major reversal classification, full historical run and checkpoint recovery.
- 2.10 release: seven targeted tests passed, including synthetic double-top neckline and boundary prefix invariance. Full historical validation and all-pattern structural validation remain pending.
- 2.11: experimental event/reclaim, flip, flag compression, curve rim, equal-level and diamond range boundaries; cross-model overlap flags and local/major reversal candidates. Two historical prefix checks enforced at runtime. Original detectors unchanged; proxies not verified geometry, no automatic deduplication or trading. Independent labels and full historical execution pending.

## 2.12 correctness challenger
Preserve 2.11. Separate geometric bounds from directional reclaim triggers; classify at-detection vs later breakout, retain retrospective outcomes separately, flag same-model overlap canonical subset without deleting evidence. Unsupported anchors remain unsupported. Geometry, independent labels, full historical run and cross-model dedup validation pending. Per-pattern context and timing counts exported in context_summary.csv. No trading.

## 2.13 experimental geometry pilot
Preserve 2.12. Six reversal types receive causal confirmed-swing shape checks, intervening necklines, depth and peak/shoulder symmetry, head prominence and detection-stage diagnostics. Thresholds experimental (1.5 mean candle range peak tolerance, 1 range depth, 0.5 range head prominence). Remaining patterns explicitly NOT_EVALUATED. Candidate revalidation only, not independent discovery or recall. Historical run and independent labels pending. No trading.

## 2.14
Integrate six accepted V2.13 swing necklines into retrospective lifecycle; reject failed geometry explicitly; retain all legacy fields. Compare same dates. Other 32 active shapes, independent discovery, independent labels and local reversal routing remain pending. No trading.

## Phase 2.15
- Preserved V2.14; nine additional confirmed-pivot shape validators with fitted upper/lower boundaries, fit residual, convergence and impulse checks, and retrospective lifecycle.
- V2.14 report metadata confirms six neckline integration and two prefix cutoffs; independent accuracy remains unknown.
- Two targeted pytest tests passed; syntax checks passed. Full historical execution and prefix checks pending local run.
- Still pending: independent discovery, local reversal routing, cross-model deduplication, 23 remaining active geometry types, independent labels. Thresholds experimental.

## V2.16 robust shape challenger
V2.15 reported 71/2120 accepted, 1541 poor line fit rejections, zero flags. Preserve V2.15. Source inspection: maximum residual across all anchors controlled rejection; fixed pre-start impulse and whole formation window; future apex classified crossed. V2.16 uses deterministic pair consensus and refit, three predeclared tolerance/consensus profiles, true-range normalization, three causal formation start alternatives, pre-consolidation impulse and apex expiry. Balanced primary; strict/relaxed diagnostics only. No trading. Existing candidate evaluation only; independent discovery, local context routing, cross-model dedup and independent labels remain pending. Three targeted tests passed; full historical run and prefix assertions pending user execution. Do not promote on acceptance alone.

## Phase 2.17 — fixed geometry and flag segmentation
V2.16 reported 414 balanced passes of 2120, 178 lifecycle confirmations, and nonnested profile results. Retain V2.16 as provisional baseline. V2.17 selects a single geometry before applying all three acceptance profiles, adds alternative flag consolidation windows, pre-consolidation extreme-based pole strength and retracement diagnostics, and records all observed rejection categories. Lifecycle remains retrospective; no trades. Thresholds are experimental. Two targeted tests passed (nested profiles and pole calculation); historical prefix assertions included but full historical run pending. Independent discovery, context routing, cross-model deduplication and independent chart labels remain pending. Do not promote based on acceptance alone.

## V2.18 independent discovery
Preserve V2.16 primary geometry and V2.17 nested profile diagnostics. V2.17 reported 342 retained, 72 removed, 114 new; confirmation counts 150 vs 125 among retained. Independent flag challenger uses confirmed pivot-5 pole and pivot-2 channel anchors, separate ledger, first accepted event per pole. UI provides candle evidence and exports independent_flags.csv. Experimental thresholds; no trades. Historical validation, independent labels, cross-model deduplication, independent lifecycle and context routing pending. Four targeted tests passed; full historical execution not run.

## V2.19 — independent lifecycle audit
Preserve V2.18 detector and V2.16 primary geometry. Add independent 50-bar lifecycle, retrospective recognition-delay breakout, causal MTF joins, same-pattern interval overlap diagnostics, review IDs and extended chart window. Five targeted tests passed. Full historical run pending. Overlap is not confirmed duplication; rejected discovery attempts, independent labels and independent discovery for other shapes remain pending. No trades.

## Phase 3.01 integrated baseline
Frozen 2.19 report bundled. 18 configurations (both flag sides, three entry methods, three ATR buffers). Fixed boundaries, no indicator filters. Experimental 1% risk, 2R target, no leverage sizing, funding omitted. Next: compare baseline then independent confirmation and standalone strategies; preserve remaining recognition backlog. Historical execution pending.

## Phase 3.02 — integrated textbook experiments
Preserve exact uploaded Phase 3.01 launcher, recognition and execution. 18 baseline controls plus 60 breakout variants (10 rules × 2 sides × 3 ATR buffers). Experimental thresholds: 4H direction, trend/pullback regime, pole >=3 ATR, retracement 15–60%, countertrend slopes, volume contraction, breakout RVOL >=1.5, body >=60%, close in outer quarter, combined. Context frozen at detection. Early/retest remain baseline only. Synthetic parity and configuration count checked; full historical and UI runtime pending. No funding, no independent accuracy claim.

## Phase 3.03
Preserve 78 controls; add 120 breakout experiments (10 RSI/momentum rules × 2 regime settings × 2 sides × 3 ATR buffers). No automatic live changes. Research screening compares matched controls; 30 resolved is a provisional prioritization threshold, 500 remains the formal minimum. Book study incomplete. MFE/MAE include exit-bar extremes and are bounds, not exact intrabar excursions. Funding omitted as before. Historical validation pending.

## Phase 3.04
Exit-only research on RSI slope + regime, ATR 0.5, both sides. Legacy and minute fixed controls; 10 experimental exit policies. Completed-minute stop updates; stop-first ambiguous minutes. Matched comparisons are portfolio-dependent, not causal proof. Full historical execution pending.

## Phase 3.05 — Conditional reversal diagnostics
Preserve Phase 3.03 fixed exit champion; Phase 3.04 results bundled. Diagnostic first-warning comparison on frozen minute-control trades, both sides. Closed 15m warnings, next-minute open counterfactual, strictly before baseline exit. Compare winner/loser warning rates and paired P&L changes. Experimental proxies, not proven reversal or causal attribution. No portfolio replay or automatic rule promotion. Historical execution pending. Full book study pending.

### Phase 3.05 reference hotfix
Ambiguous frozen pattern boundaries are excluded from failed-breakout and combined diagnostics only; other diagnostics retained. Historical reference lookup tested; full candle replay pending.

## Phase 3.05.1
26 configurations: fixed minute control and 12 gated policies per side. Profit gate: confirmed peak close >=0.5R, giveback >=0.25R, current close positive. Loss gate: close between -0.9R and -0.25R. Warnings on closed 15m bars, next minute open exit. Experimental thresholds; funding excluded. Historical parity pending.

## Phase 3.06 pilot
60 configurations, same frozen entry and minute replay. Daily chunked aggTrades aggregation, strict candle alignment, delta/CVD/RVOL/VWAP/POC and exploratory same-bin imbalance and absorption proxies. $10 bins, ranked 70% envelope is not standard contiguous value area. Full footprint, stacked diagonal imbalance, session profile, Wyckoff, textbook audit and unseen validation pending. No funding. Historical execution pending.

## 3.06.1
24 candidate configurations; BUY VWAP and SELL RVOL/delta controls; independent protection and persistence/CVD gates. Thresholds inherited; two consecutive adverse VWAP closes plus CVD and structure for confirmed reversal. Historical parity pending. Full footprint and textbook research pending.

## Phase 3.06.2
76 configurations: frozen and fixed controls plus nine independent entry/profit/loss/both hypotheses per side. Developing UTC session profile, diagonal stacks, divergence, absorption/exhaustion, VSA and failed auction proxies. Historical execution pending; textbook research incomplete.

## Phase 3.06.3
38 experiments: frozen and fixed controls, eight VWAP entry variants retaining side-specific frozen exits, nine independent protection variants per side on original side-specific entry. Experimental thresholds inherited; adaptive stack plus positive directional CVD or delta. Historical parity and unseen validation pending.

## Phase 3.06.4 — textbook correction pilot
MarketDelta Strategy Guide pp.53–54: opposite expected bar delta at session extremes/retests; implemented separately from CVD slope. Volume Profile: The Insider's Guide to Trading p.55: POC is maximum volume region. Prior developing value area used for rejection, not current bar's revised area. Wyckoff 2.0 chapter 6 absorption/initiative motivates proxy tests; exact passive replenishment cannot be established from aggTrades. Numerical thresholds (10-dollar bins, outer quarter, 2:1 aggression, 20-bar median, 0.1 ATR proximity) are experimental operational definitions, not textbook prescriptions. 60 configurations, 15m closed signals, 1m execution. 1m/5m footprint, tick-level reconstruction, weekly/anchored profiles, order-book validation and textbook-specific divergence stop remain pending. Previous phases unchanged. No historical run performed here.

## 3.06.5
48 configurations: net-cost stops, locks, ATR/structure/VWAP, partial, giveback, adaptive and independent protection. Retained BUY and SELL controls. Margin estimates only, no liquidation/funding model. Historical parity pending. Textbook sequencing and lower timeframe order-flow pending.

## Phase 3.06.6 — High win rate and profit optimization
44 configurations, 22 per side. Preserve frozen, single imbalance, retained and retained 0.5R controls. Test selective imbalance (momentum, structure, body, persistence, CVD, either, adverse VWAP context, exhaustion), partial 25/50%, cost stop, profit locks and ATR. Adverse VWAP is a context proxy, not a full regime classifier. Compare matched trades to frozen and single imbalance controls. Historical parity and performance pending; no funding or liquidation simulation. No new 1m/5m order-flow features. Thresholds experimental.

## Phase 3.06.7
66 configurations, both sides. Frozen, single imbalance, balanced, CVD and retained BE controls. Selective VWAP-context imbalance with exhaustion, structure, momentum, 1m/5m closed price structure confirmation, partial and lock alternatives. Lower timeframe confirmation is candle-based, not footprint; entries unchanged. Selective giveback stop uses close-based peak minus 0.5R, price-based not fee-adjusted. Historical parity and unseen validation pending.

## Phase 3.06.8
18 configurations: three retained champions, five experimental loss exits each. Reuse 3.06.7 daily cache. Entry and hard stops unchanged. Thresholds experimental; historical and unseen validation pending.

Phase 3.06.8 feature fix: import existing Phase 3.06.7 features alongside aggregate. No strategy changes. Historical runtime pending.

3.06.8-r2: explicit feature import alias, input schema/index diagnostics, visible build path and exception type. Synthetic feature smoke test passed; full replay pending.


## 2026-12-12 — Integrated trading theory coverage and research principle
User refinement: Dow Theory supplies trend context; price action describes behavior within that context; chart patterns and candlesticks describe formations and timing; volume, momentum/RSI, liquidity, SMC and order flow supply candidate confirmations. Risk management completes the system. Not every trend has a tradable pattern; RSI overlaps momentum and structural concepts overlap across methods. Measure incremental value, avoid redundant confirmations and permit no-trade decisions.

Coverage audit of supplied 3.06.8-r2 archive and its research log: eight of nine framework layers have documented experimental work (trend, price action, chart patterns, candlesticks, volume, momentum/RSI, order flow, risk management). A complete integrated SMC/liquidity rule suite is not established by this audit; individual liquidity proxies exist. This is 8/9 (88.9%) initial topic coverage, not completion or profitability. Recognition roadmap: 38/39 enabled (97.4%), 2/39 under detailed trading optimization (5.1%), 37/39 awaiting it (94.9%); no fully validated pattern established. Independent labels, unseen walk-forward, funding/liquidation, lower-timeframe footprint and full textbook audit remain pending. Phase 3.06.9 balanced protection is reported as the next experiment in conversation; its source is not in the audited archive. Preserve all earlier versions; test independent layers and incremental combinations by side and regime after the current experiment. No GitHub synchronization performed in this audit.


## 2026-12-12 — User-approved Phase 3 / Phase 4 research sequence
- Complete Phase 3.06.9 balanced adaptive loss protection before starting Phase 4. Review remaining Phase 3 requirements, entry failures, missed opportunities, premature exits, winner-to-loser and loser-to-winner transitions. Test BUY and SELL separately; freeze exact best candidates and preserve controls.
- Phase 3.06.9 experimental parameters: 30/45/60 minutes, adverse 0.25/0.35/0.50R, two of three confirmations (structure, momentum, order flow), 25/50% partial exits, profit protection at 0.50/0.75R. Preserve original hard stops and entries. Target 15–20% average loss reduction without sacrificing winners; not a guaranteed result.
- Phase 4 is a separate research branch: independently validate Dow Theory trend, swing structure, continuation, pullback and reversal; then price action, patterns, candlesticks, SMC, liquidity, Wyckoff, volume, RSI/momentum and order flow. Avoid redundant confirmations; permit no-trade decisions. Do not overwrite Phase 3.
- Compare A: frozen Phase 3, B: independent Phase 4, C: Phase 3 plus independently successful Phase 4 rules. Identical periods, capital, risk, fees, slippage and funding assumptions. Expand six months to one, three, five years and longer where reliable data exists; reserve unseen periods and use walk-forward validation. Evaluate expectancy, net profit, drawdown, profit factor, average losses, winner preservation, missed opportunities and regime-specific results. Select by robust evidence, not version number.
- Preserve prior research and failed experiments. Append every suggestion, parameter, finding, code fix and pending requirement to the cumulative log; reconcile weekly on weekends and verify GitHub commits. Current priority: finish Phase 3; Phase 4 and comparative tests are pending. No GitHub synchronization performed in this update.


## 2026-12-12 — Phase 3.06.9 results (verified uploaded ZIP)
66 unique configurations, 4,026 executions, 105 unique review IDs; 184 days, 113,998,739 aggTrades, 17,664 audited bars, zero reported ID gaps. July–December 2020, fees 5 bps and slippage 2 bps per side; funding and unseen validation absent. All configurations insufficient under 500 resolved threshold. BUY 5m control $2757.996615, 57.6923%, PF 2.034641, DD 3.909509%. 60min/0.35R/25% partial: $2786.932774, 57.6923%, PF 2.073804, DD 3.772215%, avg loss $78.647997, 45 winners/33 losers, no winner-to-loser. 50% partial: $2815.739794, 55.1282%, PF 2.108479, DD 3.634921%, avg loss $72.576660, 43 winners/35 losers, two winner-to-loser. Both 27 targets and 11 partial trades. Momentum 25% same settings $2642.773658, 58.974359%, PF 2.040382, DD 3.700276%. SELL confirmed champion unchanged $814.207483, 55.5556%, PF 2.200733, DD 1.873640%; additional partial protection does not improve it. Across 3843 matched comparisons no loss-to-win, 34 win-to-loss (repeated configurations). Profit reversal partials at 0.5/0.75R reduce profit. 15–20% average loss reduction target not achieved by profitable BUY variants. Provisional retain 25% balanced, 50% profit, momentum 25%, original controls and SELL confirmed. Next proposed: narrowly test intermediate partial fractions and investigate entry failures before Phase 3 freeze; Phase 4 independent Dow Theory remains separate, followed by long-tenure A/B/combined comparison. GitHub sync not performed.

## 2026-12-12 — Phase 3.07 all-pattern baseline (verified results ZIP)
User approved two BUY champions (momentum 25% win-rate and 5m 25% balanced), SELL confirmed, all-pattern baseline before individual optimization; preserve Phase 2 recognition and tune only demonstrated defects. 39 catalog, 38 eligible, 37 traded, 12,637 recognition rows, 11,466 directional candidates. Liquidity Sweep Reversal unsupported; Bearish Pennant zero trades. 184 days, 113,998,739 aggTrades, 17,664 bars, zero reported ID gaps. Balanced ALL 334 trades 158 wins/176 losses, 47.3054%, $2474.55 benchmark, PF1.2265 DD9.7463%; win-rate ALL 338 trades 159/179, 47.0414%, $2009.01 PF1.1837 DD9.9302%. Independent pattern totals 1386/1389; positive benchmark patterns 17/15; positive fixed margin 16/15; positive compounded 10/10. Fixed $100 margin 10x balanced winners $2036.65 losses $1953.59 net $83.06; win-rate $1995.91/$2040.92 net -$45.02. Compounded $100 ends $3.35/$0.81, DD98.08%/99.49%. BUY balanced 210 trades 108 wins fixed +$441.50; SELL 124 trades 50 wins -$358.44. Win-rate BUY 210/109 +$356.65; SELL 128/50 -$401.67. Flag exact benchmark parity confirmed: bull 78 trades $2786.93/$2642.77; bear 27 $814.21 both. Strong additional candidates accumulation breakout 124/125 trades $2024.42/$2137.92, equal lows 55 trades $987.11/$1058.88. Worst benchmark distribution breakdown -$1211.33, double top -$1175.58, support-to-resistance flip -$793.88 both. 2186/2182 ALL overlap skips; 8252 no-entry,2856 regime,1117 orderflow,664 RSI,177 invalid/wide stop,2 missing detection across configurations. 6285 report trade rows include repeated scopes, not unique executions. Boundary proxy experimental, funding excluded, liquidation approximate, replenishment assumed, unseen validation absent. Next: preserve baseline; audit recognition and pattern-specific entry semantics, optimize individual patterns against own baseline, compare winner preservation and dollar losses, test risk sizing separately. Phase 4 pending. GitHub sync pending.

## Phase 3.08.0 — verified Double Top audit, 2026-12-12
Audit only; no promotion. 52 SELL trades, 14 wins/38 losses, WR26.92%, benchmark -$1175.58, PF0.398, DD12.71%; fixed $100 10x net -$302.39, winners $99.89, losses $402.28; compounded $3.03, DD97.40%. Signal exits 29 losses/10 wins, net -$209.00; 8 stops -$143.66; 4 targets +$51.86; 1 timeout -$1.59. Loss_confirmed 24 losses; profit trigger 10 wins/5 losses. Losing MFE >= .25/.5/.75/1/1.5R: 23/11/7/3/1. 329 skips: 191 no entry,67 orderflow,66 regime,4 RSI,1 invalid stop. All 52 geometry rows unverified. Next: causal geometry audit and matched exit replay; preserve baseline and profitable patterns; optimize Double Top first, then Distribution Breakdown, Support to Resistance Flip, Equal Highs. Rerun full portfolio after accepted changes. Phase 4 on hold; GitHub sync pending.


## Phase 3.08.1 — Geometry audit (2026-12-12)
Source: Phase3_08_1_results.zip, six files. Audit only; no manual validation. 401 candidates: 196 pass proxy, 205 fail prior-uptrend proxy only. Thresholds: 24 bars prior rise >=2 ATR, peak gap <=1.5 ATR, depth >=1 ATR, pivot 3. Of 52 trades, pass 34 (9 wins,25 losses,26.47%, fixed $100 x10 P&L -197.314183); fail 18 (5 wins,13 losses,27.78%, -105.071645). Average losses 10.097831 and 11.525451 respectively. 51 trades have neckline close flag true; one false is a winner. 329 skip records: 152 pass,177 fail. Geometry alone does not improve win rate. Do not promote a hard gate based on retrospective subset. Next: verify causal geometry and timestamps, compare prior-trend alternatives, replay identical entries with original hard SL/TP and without signal exits, then test early/breakout/retest independently. Preserve baseline and all profitable patterns; no Phase 4. GitHub sync pending. No new trading configuration validated.

## Phase 3.08.2 — Double Top independent experiments (implementation, results pending)
Preserve Phase 3.07 control: 52 SELL trades, 14 winners, 38 losers, fixed $100 x10 P&L -302.385828 approximately. Geometry audit: 196/401 pass proxy; 34 executed pass, 18 fail; 51/52 executed have neckline close before entry. DT01 exact control, DT02 prior rise, DT03 peak volume decline, DT04 both, DT05 actual trough boundary, DT06 original hard stop/target only, DT07 closed neckline reclaim exit instead of existing signal exits. Existing entry filters retained; no other patterns changed. Compare matched entry timestamps and IDs, skipped winners/losers, fixed and compounded results. No promotion until execution and later unseen validation. Funding absent, liquidation stress approximate, fixed margin replenishment assumed. Syntax checks only; historical runtime and GitHub sync pending.
