# QUANT INTELLIGENCE X

A modular cryptocurrency market-intelligence platform for Spot and Futures research, early-momentum detection and technical analysis. **PAPER TRADING ONLY** — no live-order functionality or exchange credentials.

## Initial foundation
- FastAPI backend and React + TypeScript frontend.
- Public Binance market-data adapter with separate Spot and Futures endpoints.
- EMA, RSI, MACD, ATR, Bollinger Bands, relative-volume and explainable Pre-Explosion scoring.
- Docker-based local development; PostgreSQL and Redis services reserved for persistence and caching.
- Arabic/English interface foundation and responsive dashboard.

## Run
`docker compose up --build`

Web: http://localhost:5173 · API docs: http://localhost:8000/docs

Provider access may vary by network or jurisdiction. Provider errors are surfaced; missing data is never fabricated. Scores are heuristic research signals, not guarantees or investment advice.
