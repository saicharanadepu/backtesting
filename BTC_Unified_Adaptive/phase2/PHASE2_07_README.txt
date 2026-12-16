Phase 2.07 combined recognition baseline
Run python -m streamlit run crypto_strategy_backtesting_parallel.py
Select Recognition · Phase 1 + Phase 2.07. Dates July 1 through December 31 2020.
Phase 1 uses existing audit and contextual regime implementation; Phase 2 uses unchanged 2.06 detectors and 30-day available warmup. Context is joined at closed timestamps. All candidates retained for diagnosis. Routing is formation suitability, not trade eligibility or accuracy. No trades. Manual review required for precision/recall. No full historical run or live UI validation performed. Checkpoint resume not added.
