# R009 textbook measured-move + frozen filters — exploratory

Rectangle principles verified against StockCharts ChartSchool (https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/rectangle) and Fidelity's technical analysis session (https://media.fidelity.com/assets/Fidelity.com_VMS/904/347/TA_Session_3_Identifying_Chart_Patterns.pdf). Two comparable upper and lower reactions establish a candidate; closing breakout confirms direction; measured target is projected rectangle height beyond broken level. Volume expansion and retest are supporting evidence; intraday adaptive rules are our experimental translation, not textbook thresholds.

Same R008 development events and 5m candles. Separate candidate file. Keep baseline context gate and structural stop; instead of arbitrary fixed 2R target, project measured move and reject entry when insufficient remaining distance to reach gross 2R. 2R is the project's experimental hurdle, not textbook universal rule. Reuse exact V010 Supertrend(10,3) function from its source AST, same 1h momentum helper (close relative to EMA20 and 3-bar close), same hourly RVOL>=1.2 from prior 20-hour median and 15m UTC session VWAP helper. These are existing tested research components; the combined configuration is new, not an exact frozen candidate or proven strategy. Reuse R008 fee, slippage, fixed risk and one-active-trade assumptions. No funding/liquidation modeled.

| Developing breakout version | signals | trades | wins | net USDT |
|---|---:|---:|---:|---:|
| Textbook measured target + context | 31 | 12 | 2 | -960.57 |
| + Supertrend | 28 | 8 | 2 | -354.52 |
| + all frozen filters | 14 | 3 | 1 | -48.57 |

Retest: textbook 3 trades all losses (-404.47), ST 3 all losses (-404.47), all filters 2 all losses (-264.27). No mature entries. All nonempty cohorts negative. 19 of 31 textbook breakout signals rejected on invalid risk/insufficient 2R remaining room (combined skip category). Smaller losses also reflect fewer trades and are not proof of higher edge. Two unit tests verify measured target and inadequate RR rejection. No independent historical prefix test of R009 completed; R008 baseline prefix tested previously. Do not freeze. Next isolate missed measured moves due to delayed confirmation and compare early boundary-cross 5m signals after rectangle formation with 15m confirmation baseline, while preserving the one-hour direction gate and avoiding lookahead. No production or holdout changes.

Run: python rectangle_textbook_replay.py REPORT_DIR R008_EVENTS_CSV NEW_OUTPUT_DIR --engine V010_DIR
