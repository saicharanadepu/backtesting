# Bearish continuation development tracker — 2026-12-19

All results are on the same 2020–2022 development replay. Individual 10,000 USDT starting balances; not portfolio results. No fresh unseen validation.

| Study | New configurations | Main observation | Decision |
|---|---:|---|---|
| V015 | 90 | Best +165.66 USDT / 5 trades | Research only |
| V016 | 200 | Best +195.39 USDT / 1 trade | Reject ranking by profit |
| V017 | 16 | Local stop worse in 14/16 | Retain original stop |
| V018 | 16 | Measured target improved 16/16; best +222.37 / 5 trades | Challenger only |
| V019 | 64 | Prior trend 2/16 improved; compression/expansion 0/16; false-break 8/16; combined 0 trades | Reject universal filters, retain retest-specific challenger |

Total: 386 distinct experimental configurations; 402 executions including 16 exact V019 repeat controls. The static and adaptive exit pairs were frequently identical; comparisons are not independent trials. No approved bearish rectangle strategy.

## Pattern queue
| Pattern | Saved 2020–2022 detections | Both HTFs bearish at detection | Status |
|---|---:|---:|---|
| Bear Flag | 1341 | 256 | Development shortlist, unseen-data validation pending |
| Bearish Rectangle | 289 | 41 | Research on hold; no qualified candidate |
| Descending Triangle | 336 | 50 | NEXT: validate flat support and descending resistance, retain bidirectional diagnostics, compare close/retest/displacement entries under bearish continuation context |
| Bearish Pennant | 164 | 28 | Queue: confirm impulse/pole and converging boundaries |
| Distribution Breakdown | 3166 | 544 | Queue: distinguish from existing BTC2409 bearish breakdown momentum experiments; deduplicate overlap |

Detection counts are not independent setups, trade counts, or evidence of profitability. Descending triangle has more saved detections and strict-context candidates than pennant; its support geometry makes breakdown comparison tractable. The archived phase-2 CSV stores boundary values but omits trendline slopes/anchors, so confirm geometry causally before full entry/exit research. Preserve all prior four locked development configurations in historical_validation; production remains untouched.

## Traceability
Review NOTES.md for rules, decisions, test windows, and reproduction commands. Summary and annual reports per run and entry_quality_comparison.csv hold metrics. No strategy promotion until unseen evaluation.

### V023 addendum — context sensitivity
32 additional configurations, consisting of two 16-comparison studies. In the isolated extension, 6 improved and 10 worsened; best matched ATR-normal breakdown increased from 5 to 10 trades and +222.37 to +257.86 USDT, with 70% vs 80% win rate. The stricter-Dow alternative produced 8 improvements and 8 declines. Cumulative: 418 distinct experimental configurations, 434 executions including repeat controls. Strict 1H/4H remains baseline; nonopposed 4H is a challenger, not approved. See NOTES.md and context_relax_comparison.csv.
