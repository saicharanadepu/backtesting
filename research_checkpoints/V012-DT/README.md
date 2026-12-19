# V012-DT — inherited V002–V010 configuration replay
Research only; no freeze or deployment. Preserves V011-DT and all prior checkpoints.

Reuses 2,327 archived Phase 2 Double Top candidates and Phase 1 V1.76 snapshots from the same verified private 2020–2022 BTCUSDT USD-M replay as V011-DT. No candle inputs are committed. All 40 unique variant identities in V010 (cumulative V002–V010) are applied to each of five independently generated Double Top entry styles (early, breakdown, retest, displacement, adaptive displacement-or-retest): **200 configuration runs**. V011-DT supplies the no-extra-confirmation/no-Supertrend fixed baseline control; V001 did not originally define a Double Top candidate.

Original V010 confirmation helpers and callback are reused. Short-side Double Top is new: underlying entry signals use the archived Double Top neckline and 5m next-open fills; the 1h pattern watch uses the same geometry detector, then a later closed-hour neckline break (629 candidates, 222 confirmations, not executed trades). A confirmed 1h target can replace the 15m structural target, including original strict-extension option. V003–V005 target protection and trails, V006 structure/momentum, V007 VWAP/RVOL, V008 EMA, V009 Phase 1 regime, V010 ATR signal filtering are all represented. DT mirrors Double Bottom pattern-specific ATR ranges and reversal lifecycle on the short side, a provisional choice. V009/V010 watch qualification uses EMA stack plus momentum (provisional inherited reversal policy). Entry requires both bearish 1h/4h; 15m Supertrend(10,3) closed at entry. The code ports genuinely shared version rules, **not** the original pattern-specific BF/BEF/DB entry and stop engines, which have no exact DT equivalent.

Baseline uses fixed 2R and 150-bar timeout. Original V010 adaptive and watch callback retains its different structural targets and may run past baseline timeout; this is a replication of the inherited research behavior, **not** execution-parity evidence. Stop/fee/slip/risk same as V011-DT; no funding, raw orderflow or tick execution. Closed equity DD is not intratrade drawdown.

|Breakdown configuration|Trades|Win rate|Net USDT|PF|Closed DD|
|---|---:|---:|---:|---:|---:|
|V002 baseline|70|41.43%|-559.43|0.86|10.80%|
|V009 regime nonconflict baseline|39|46.15%|349.27|1.17|4.40%|
|V010 normal ATR baseline|30|53.33%|809.49|1.57|3.65%|
|V010 dual ATR baseline|33|51.52%|832.47|1.52|3.44%|
|V010 dual ATR watch|32|46.88%|551.65|1.33|3.02%|

25 of 200 variants positive. Top dual ATR baseline annual P&L: 2020 +142.32, 2021 +743.97, 2022 -53.83; normal ATR baseline +142.32, +664.34, +2.82. Small samples, concentration in 2021 and repeated development data mean neither is validated. Retain both for frozen unseen testing rather than optimize further against 2020–2022. Next suggested experiment: explicit *prior* bullish 15m structure at first peak, as distinct from bearish higher-timeframe entry; current geometry does not enforce that test. V013-DT tests a less rigid higher-timeframe condition separately.

Run from this directory with the existing repository's V010 and V011-DT sibling directories:
```sh
python replay_versions.py --replay /path/to/unpacked/replay --out results
python validate.py --replay /path/to/unpacked/replay --out results
```
Validated 200 summaries, annual/ledger metrics, unique phase IDs and correct closed 1h/4h directions for all 11,114 ledger rows (not distinct trades). Phase 1/2 were reused, not independently rebuilt or verified for pattern recognition precision. See compressed trade report and validation.txt.
