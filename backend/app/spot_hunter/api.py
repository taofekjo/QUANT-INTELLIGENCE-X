from __future__ import annotations

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .scanner import SpotUniverseScanner

app = FastAPI(
    title="Spot Hunter Pro",
    version="1.0.0",
    description="Binance Spot opportunity scanner. Public market data only; paper analysis only.",
)
scanner = SpotUniverseScanner()


class TrackPrice(BaseModel):
    price: float = Field(gt=0)


@app.get("/health")
async def health():
    return {
        "status": "ok", "service": "spot-hunter-pro",
        "exchange": "BINANCE", "market_type": "SPOT",
        "execution_mode": "PAPER", "live_execution_enabled": False,
    }


@app.get("/config")
async def config():
    cfg = scanner.engine.config
    return {
        "exchange": cfg.exchange, "market_type": cfg.market_type,
        "execution_mode": cfg.execution_mode, "timeframes": list(cfg.timeframes),
        "minimum_signal_score": cfg.min_score,
        "minimum_timeframe_alignment": cfg.min_timeframe_alignment,
        "live_execution_enabled": False,
    }


@app.post("/api/spot-hunter/scan")
async def scan():
    try:
        return await scanner.scan_once()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Public Spot scan failed: {type(exc).__name__}") from exc


@app.post("/api/spot-hunter/track/{symbol}")
async def track(symbol: str, payload: TrackPrice):
    try:
        return scanner.engine.update_tracking(symbol.upper(), payload.price)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
