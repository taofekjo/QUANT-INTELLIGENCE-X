from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .scanner import SpotUniverseScanner

scanner = SpotUniverseScanner()


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(scanner.run_forever(interval_seconds=60))
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="Spot Hunter Pro",
    version="1.0.0",
    description="Binance Spot opportunity scanner. Public market data only; paper analysis only.",
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=["https://spot-hunter-pro-app.onrender.com"], allow_credentials=False, allow_methods=["GET", "POST", "OPTIONS"], allow_headers=["*"])


class TrackPrice(BaseModel):
    price: float = Field(gt=0)


@app.get("/health")
async def health():
    return {
        "status": "ok", "service": "spot-hunter-pro",
        "exchange": "BINANCE", "market_type": "SPOT",
        "execution_mode": "PAPER", "live_execution_enabled": False,
        "scanner_running": scanner.is_running,
    }


@app.get("/config")
async def config():
    cfg = scanner.engine.config
    return {
        "exchange": cfg.exchange, "market_type": cfg.market_type,
        "execution_mode": cfg.execution_mode, "timeframes": list(cfg.timeframes),
        "minimum_signal_score": cfg.min_score,
        "minimum_timeframe_alignment": cfg.min_timeframe_alignment,
        "scan_interval_seconds": 60, "max_symbols_per_cycle": scanner.max_symbols,
        "live_execution_enabled": False,
    }


@app.get("/api/spot-hunter/results")
async def latest_results():
    if scanner.latest_result is None:
        return {"status": "SCANNING", "last_error": scanner.last_error, "signals": []}
    return scanner.latest_result


@app.post("/api/spot-hunter/scan")
async def scan_now():
    try:
        result = await scanner.scan_once()
        scanner.latest_result = result
        scanner.last_error = None
        return result
    except Exception as exc:
        scanner.last_error = type(exc).__name__
        raise HTTPException(status_code=502, detail=f"Public Spot scan failed: {type(exc).__name__}") from exc


@app.post("/api/spot-hunter/track/{symbol}")
async def track(symbol: str, payload: TrackPrice):
    try:
        return scanner.engine.update_tracking(symbol.upper(), payload.price)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/spot-hunter/market/{symbol}/candles")
async def market_candles(
    symbol: str,
    timeframe: str = Query(default="15m", pattern="^(1m|5m|15m|1h|4h|1d)$"),
    limit: int = Query(default=120, ge=60, le=500),
):
    """Read-only public Binance Spot candles for the dashboard chart."""
    normalized = symbol.upper()
    if not normalized.endswith("USDT") or "/" in normalized or normalized.endswith(("PERP", "BULL", "BEAR")):
        raise HTTPException(status_code=422, detail="Use a Binance Spot USDT symbol")
    try:
        rows = await scanner.provider.klines(normalized, timeframe, limit)
        candles = [
            {"time": int(row[0]), "open": float(row[1]), "high": float(row[2]),
             "low": float(row[3]), "close": float(row[4]), "volume": float(row[5])}
            for row in rows
        ]
        return {"symbol": normalized, "timeframe": timeframe, "candles": candles, "source": "BINANCE_PUBLIC_SPOT"}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Public candle request failed: {type(exc).__name__}") from exc
