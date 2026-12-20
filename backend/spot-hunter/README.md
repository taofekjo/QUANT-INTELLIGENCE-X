# SPOT HUNTER PRO — Engine v1

Standalone Spot opportunity engine package for Binance Spot public market data.

## Safety boundaries
- Binance Spot only; USDT-quoted spot symbols only.
- PAPER / analysis mode only. No API-key support, signed endpoints, order placement, Futures, margin, or withdrawal code.
- The score is a confluence index, **not** a calibrated probability of profit.
- No signal is guaranteed. Validate using out-of-sample backtests and forward paper trading.

## Four analysis schools
1. Wyckoff: range accumulation, spring/reclaim, SOS and LPS retest.
2. Smart Money Concepts: liquidity sweep, BOS, bullish FVG and order-block displacement.
3. ICT concepts: dealing-range discount, liquidity raid and displacement.
4. Classical technical analysis: EMA trend, RSI, MACD histogram, VWAP, volume expansion and resistance break.

## Timeframes
1m, 5m, 15m, 1h, 4h, 1d. Each timeframe is scored separately, then combined with a weighted multi-timeframe model. Entry-ready requires at least 3 of 4 schools to agree, 15m/1h confirmation, and the configured timeframe alignment.

## Package usage
```python
from app.spot_hunter import SpotHunterEngine

engine = SpotHunterEngine()
signal = engine.analyze(
    "BTCUSDT",
    {"1m": candles_1m, "5m": candles_5m, "15m": candles_15m,
     "1h": candles_1h, "4h": candles_4h, "1d": candles_1d},
    order_book={"bids": bids, "asks": asks},
    spread_pct=0.04,
    quote_volume_24h=50_000_000,
)
print(signal.to_dict())
```

The caller supplies candle arrays in dict or Binance kline-array format. The public adapter in `binance_spot.py` fetches public Spot data only. `SpotUniverseScanner` discovers active USDT Spot pairs, filters by quote-volume, downloads the six timeframes and order book, then ranks the results. It defaults to the 30 most liquid candidates per cycle with bounded concurrency.

## Signal lifecycle
- WATCH: incomplete confluence.
- PRE_EXPLOSION: accumulation/liquidity clues are developing before full breakout confirmation.
- ENTRY_READY: score and strict multi-timeframe + school agreement gates are met.
- INVALIDATED is reserved for downstream signal lifecycle management.

Entry zone, ATR stop and three R-multiple targets are estimates. Refresh the analysis with each new closed candle. Track target progress from observed prices; never interpret the score as a win-rate.

## Run the isolated API service\n\nFrom the repository's `backend/` directory:\n\n```bash\npython -m pip install -r requirements.txt\nuvicorn app.spot_hunter.api:app --host 0.0.0.0 --port 8000\n```\n\nEndpoints: `GET /health`, `GET /config`, `GET /api/spot-hunter/results`, `POST /api/spot-hunter/scan`, and `POST /api/spot-hunter/track/{symbol}`. On service startup, the scanner begins a bounded 60-second cycle over up to 30 liquid Spot/USDT pairs. Target tracking and the latest scan snapshot are in-memory for this first engine release and reset when the process restarts.\n\n## Tests
From `backend/`:
```bash
python -m pip install -r requirements.txt pytest
python -m pytest -q
```
