# XTrend + QQE 15m — Isolated Test Portfolio

This portfolio is deliberately isolated from every other strategy portfolio and ledger.

## Capital allocation
- Starting capital: $10,000 USD
- BTC: 50% = $5,000
- ETH: 25% = $2,500
- ZEC: 25% = $2,500

## Strategy contract
- Timeframe: 15 minutes.
- Long entry: XTrend green/bullish and QQE bullish crossover, confirmed on a closed candle.
- Short entry: XTrend red/bearish and QQE bearish crossover, confirmed on a closed candle.
- Long exit: XTrend red/bearish and QQE bearish crossover.
- Short exit: XTrend green/bullish and QQE bullish crossover.
- Long stop: below nearest confirmed support, with configurable ATR buffer.
- Short stop: above nearest confirmed resistance, with configurable ATR buffer.
- Do not reverse on the same candle; close first and require a fresh entry signal.
- Execute at the next bar open to avoid look-ahead.
- Compare opposite-signal exits with separate fixed-R target variants; do not silently combine the two.

## Isolation requirements
Separate portfolio ID, cash balances, asset allocation, positions, trade IDs, realized/unrealized P&L, fees, and equity curve. No strategy outside this portfolio may consume its capital or positions. Market candle cache may be shared read-only.

## Pending dependency
The exact XTrend Pine Script/source is required before implementing its calculation. Do not substitute a guessed XTrend formula. QQE source supplied by the user is the Glaz-modified QQE MT4 v4 script.

## Validation
Report BTC, ETH, ZEC and combined portfolio metrics independently: trades, win rate, net P&L, profit factor, expectancy, max drawdown, fees/slippage, long/short breakdown, exit reasons, and out-of-sample results.
