# QUANT INTELLIGENCE X
Multi-engine cryptocurrency market intelligence for Spot and USDT-M Futures.

## Safety
**PAPER TRADING ONLY.** The platform has no live order placement, API-key storage or exchange trading credentials. Research scores are heuristics, not predictions or financial advice.

## Engines
- Pre-Explosion radar: relative volume, EMA trend, MACD momentum, volatility compression, RSI zone and range breakout evidence.
- Technical analysis: EMA, RSI, MACD, ATR, Bollinger Bands.
- Order flow: public aggregate-trade buy/sell quote flow and delta proxy.
- Liquidity intelligence: public order-book depth, imbalance, spread and largest visible levels.
- Derivatives: Futures open interest and current funding/mark/index data.
- Market structure: rolling swing levels and simple break-of-structure checks.
- Multi-timeframe: 5m, 15m, 1h, 4h and 1d trend alignment.
- Market regime: trend and realized candle-return volatility classification.
- Risk calculator and simplified EMA crossover historical backtest.

## API
- `/api/v1/intelligence/pre-explosion`
- `/api/v1/intelligence/technical`
- `/api/v1/intelligence/order-flow`
- `/api/v1/intelligence/liquidity`
- `/api/v1/intelligence/derivatives`
- `/api/v1/intelligence/structure`
- `/api/v1/intelligence/multi-timeframe`
- `/api/v1/intelligence/regime`
- `/api/v1/intelligence/backtest`
- `/api/v1/intelligence/risk-plan`
- `/api/v1/intelligence/symbols`

Data is sourced from public Binance endpoints. Provider access can vary by region and network; failures are surfaced rather than replaced with fake data. Order-book depth and aggregate trades are snapshots, not historical full-depth reconstruction. The backtest is simplified and excludes slippage.
