from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

from .binance_spot import BinanceSpotPublic
from .engine import SpotHunterEngine
from .models import TIMEFRAMES


class SpotUniverseScanner:
    """Discovers liquid Binance Spot/USDT markets and ranks early/confirmed setups."""

    def __init__(
        self, engine: SpotHunterEngine | None = None, provider: BinanceSpotPublic | None = None,
        *, max_symbols: int = 30, concurrency: int = 4, candle_limit: int = 120,
    ):
        self.engine = engine or SpotHunterEngine()
        self.provider = provider or BinanceSpotPublic()
        self.max_symbols = max(1, min(int(max_symbols), 100))
        self.concurrency = max(1, min(int(concurrency), 8))
        self.candle_limit = max(60, min(int(candle_limit), 500))
        self.latest_result: dict[str, Any] | None = None
        self.last_error: str | None = None
        self.is_running = False
        self._rotation_cursor = 0
        self._cycle_number = 0

    async def _scan_symbol(self, symbol: str, ticker: dict[str, Any], semaphore: asyncio.Semaphore):
        async with semaphore:
            results = await asyncio.gather(
                *(self.provider.klines(symbol, tf, self.candle_limit) for tf in TIMEFRAMES),
                self.provider.order_book(symbol, 20),
                return_exceptions=True,
            )
        candles = {}
        errors = []
        for tf, result in zip(TIMEFRAMES, results[:len(TIMEFRAMES)]):
            if isinstance(result, Exception):
                errors.append(f"{tf}: {type(result).__name__}")
            else:
                candles[tf] = result
        if "15m" not in candles and "1h" not in candles:
            return None, {"symbol": symbol, "errors": errors or ["No usable candles"]}
        book = results[-1] if not isinstance(results[-1], Exception) else None
        spread_pct = None
        if book and book.get("bids") and book.get("asks"):
            bid, ask = float(book["bids"][0][0]), float(book["asks"][0][0])
            mid = (bid + ask) / 2
            if mid > 0:
                spread_pct = (ask-bid) / mid * 100
        signal = self.engine.analyze(
            symbol, candles, order_book=book, spread_pct=spread_pct,
            quote_volume_24h=float(ticker.get("quoteVolume", 0) or 0),
        )
        if errors:
            signal.warnings.extend([f"Partial data: {item}" for item in errors])
        return signal, None

    async def run_forever(self, interval_seconds: int = 60) -> None:
        """Run bounded Spot scan cycles continuously; never execute trades."""
        self.is_running = True
        try:
            while True:
                try:
                    self.latest_result = await self.scan_once()
                    self.last_error = None
                except Exception as exc:
                    self.last_error = type(exc).__name__
                await asyncio.sleep(max(30, int(interval_seconds)))
        finally:
            self.is_running = False

    async def scan_once(self) -> dict[str, Any]:
        """One public-data scan cycle. This method cannot place orders."""
        info, tickers = await asyncio.gather(
            self.provider.exchange_info(), self.provider.tickers_24h()
        )
        tradable = {item["symbol"] for item in info.get("symbols", [])}
        liquid = [
            row for row in tickers
            if row.get("symbol") in tradable
            and float(row.get("quoteVolume", 0) or 0) >= self.engine.config.min_quote_volume_usd
        ]
        liquid.sort(key=lambda row: float(row.get("quoteVolume", 0) or 0), reverse=True)
        # Rotate through the full eligible universe instead of scanning only the
        # highest-volume symbols forever. Liquidity ranking is retained within
        # each window; every eligible symbol is reached over successive cycles.
        universe_count = len(liquid)
        if universe_count:
            start = self._rotation_cursor % universe_count
            ordered = liquid[start:] + liquid[:start]
            selected = ordered[:self.max_symbols]
            self._rotation_cursor = (start + len(selected)) % universe_count
        else:
            selected = []
        self._cycle_number += 1
        semaphore = asyncio.Semaphore(self.concurrency)
        results = await asyncio.gather(
            *(self._scan_symbol(row["symbol"], row, semaphore) for row in selected),
            return_exceptions=True,
        )
        signals, failures = [], []
        for row, result in zip(selected, results):
            if isinstance(result, Exception):
                failures.append({"symbol": row["symbol"], "errors": [type(result).__name__]})
                continue
            signal, failure = result
            if failure:
                failures.append(failure)
            elif signal:
                signals.append(signal.to_dict())
        # Rank early setups ahead of late/extended moves. Price acceleration is
        # a tie-breaker only, never a standalone signal trigger.
        ticker_by_symbol = {row["symbol"]: row for row in selected}
        for item in signals:
            ticker = ticker_by_symbol.get(item["symbol"], {})
            acceleration = float(ticker.get("priceChangePercent", 0) or 0)
            item.setdefault("metadata", {})["price_change_24h_pct"] = acceleration
            item["metadata"]["scan_cycle"] = self._cycle_number
        signals.sort(key=lambda item: (
            item["status"] == "PRE_EXPLOSION",
            item["status"] == "ENTRY_READY",
            item["score"] - max(0.0, float(item.get("metadata", {}).get("price_change_24h_pct", 0)) - 12.0) * 0.35,
            float(ticker_by_symbol.get(item["symbol"], {}).get("quoteVolume", 0) or 0),
        ), reverse=True)
        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "exchange": "BINANCE", "market_type": "SPOT", "execution_mode": "PAPER",
            "universe_size": len(tradable), "liquid_candidates": len(liquid),
            "scanned": len(selected), "signals": signals, "failures": failures,
            "cycle_number": self._cycle_number,
            "rotation_cursor": self._rotation_cursor,
            "coverage_note": "Eligible USDT Spot universe is scanned in rotating batches; one cycle is not a full-universe scan.",
            "live_execution_enabled": False,
        }
