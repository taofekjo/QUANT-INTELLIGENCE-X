# QUANT INTELLIGENCE X
Multi-engine cryptocurrency market research for Binance Spot and USDT-M Futures.

**PAPER TRADING ONLY.** No live-order placement or exchange trading credentials.

## Engines
Pre-Explosion; EMA/RSI/MACD/ATR/Bollinger technical suite; aggregate-trade order flow and CVD proxy; visible order-book liquidity and spread; Futures open interest and funding; swing structure/BOS; multi-timeframe alignment; volatility/trend regime; large public trade prints; deterministic evidence explanations; top-volume USDT universe scanner; risk sizing; simplified EMA crossover backtesting.

## Important data boundaries
Public REST snapshots are not a full institutional feed. Order book and aggregate trades are current snapshots; CVD is a sampled proxy. Large prints are not wallet/on-chain whale identification. Regime and structure definitions are intentionally simple heuristics. The universe scanner checks a limited number of highest-quote-volume USDT markets, not all tokens or DEX listings. Backtesting excludes slippage and final open positions. Provider/network restrictions may cause missing data; the app surfaces errors and does not invent values.

## Local run
`docker compose up --build`
API docs: `/docs`.
