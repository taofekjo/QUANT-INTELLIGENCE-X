from __future__ import annotations

import httpx


class BinanceSpotPublic:
    """Unauthenticated Binance Spot market-data adapter. No trading endpoints exist here."""

    BASE_URL = "https://api.binance.com"

    def __init__(self, base_url: str | None = None, timeout: float = 12.0):
        self.base_url = (base_url or self.BASE_URL).rstrip("/")
        self.timeout = timeout

    async def _get(self, path: str, params: dict | None = None):
        async with httpx.AsyncClient(timeout=self.timeout, headers={"User-Agent": "SpotHunterPro/1.0"}) as client:
            response = await client.get(f"{self.base_url}{path}", params=params)
            response.raise_for_status()
            return response.json()

    async def exchange_info(self) -> dict:
        data = await self._get("/api/v3/exchangeInfo")
        symbols = [s for s in data.get("symbols", [])
                   if s.get("status") == "TRADING"
                   and s.get("isSpotTradingAllowed")
                   and s.get("quoteAsset") == "USDT"
                   and s.get("symbol", "").endswith("USDT")]
        return {"symbols": symbols, "market_type": "SPOT"}

    async def klines(self, symbol: str, interval: str, limit: int = 500) -> list:
        if interval not in ("1m", "5m", "15m", "1h", "4h", "1d"):
            raise ValueError("Unsupported Spot timeframe")
        if not symbol.endswith("USDT") or "/" in symbol:
            raise ValueError("Only USDT-quoted Spot symbols are accepted")
        limit = max(60, min(int(limit), 1000))
        return await self._get("/api/v3/klines", {"symbol": symbol, "interval": interval, "limit": limit})

    async def tickers_24h(self) -> list[dict]:
        """Return public 24h ticker snapshots for all symbols."""
        return await self._get("/api/v3/ticker/24hr")

    async def ticker_24h(self, symbol: str) -> dict:
        if not symbol.endswith("USDT"):
            raise ValueError("Only Spot USDT symbols are accepted")
        return await self._get("/api/v3/ticker/24hr", {"symbol": symbol})

    async def order_book(self, symbol: str, limit: int = 20) -> dict:
        if not symbol.endswith("USDT"):
            raise ValueError("Only Spot USDT symbols are accepted")
        return await self._get("/api/v3/depth", {"symbol": symbol, "limit": min(max(limit, 5), 100)})
