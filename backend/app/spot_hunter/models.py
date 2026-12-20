from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


TIMEFRAMES = ("1m", "5m", "15m", "1h", "4h", "1d")


@dataclass(frozen=True)
class Candle:
    timestamp: int
    open: float
    high: float
    low: float
    close: float
    volume: float

    @classmethod
    def from_value(cls, value: Any) -> "Candle":
        if isinstance(value, cls):
            candle = value
        elif isinstance(value, dict):
            candle = cls(
                timestamp=int(value.get("timestamp", value.get("time", 0))),
                open=float(value["open"]), high=float(value["high"]),
                low=float(value["low"]), close=float(value["close"]),
                volume=float(value["volume"]),
            )
        else:
            # Binance kline array: [open_time, open, high, low, close, volume, ...]
            candle = cls(int(value[0]), float(value[1]), float(value[2]),
                         float(value[3]), float(value[4]), float(value[5]))
        values = (candle.open, candle.high, candle.low, candle.close, candle.volume)
        if not all(map(_finite, values)):
            raise ValueError("Candle contains a non-finite number")
        if candle.low <= 0 or candle.high < candle.low or candle.volume < 0:
            raise ValueError("Invalid OHLCV candle")
        if not candle.low <= candle.open <= candle.high:
            raise ValueError("Open is outside candle range")
        if not candle.low <= candle.close <= candle.high:
            raise ValueError("Close is outside candle range")
        return candle


def _finite(value: float) -> bool:
    return value == value and abs(value) != float("inf")


class SignalStatus(str, Enum):
    WATCH = "WATCH"
    PRE_EXPLOSION = "PRE_EXPLOSION"
    ENTRY_READY = "ENTRY_READY"
    INVALIDATED = "INVALIDATED"


@dataclass
class EngineConfig:
    market_type: str = "SPOT"
    execution_mode: str = "PAPER"
    exchange: str = "BINANCE"
    timeframes: tuple[str, ...] = TIMEFRAMES
    min_score: float = 85.0
    strong_score: float = 90.0
    ultra_score: float = 95.0
    min_timeframe_alignment: int = 4
    minimum_candles: int = 60
    risk_atr_multiple: float = 1.6
    target_r_multiples: tuple[float, ...] = (1.0, 2.0, 3.0)
    max_spread_pct: float = 0.35
    min_quote_volume_usd: float = 100_000.0
    require_closed_candles: bool = True

    def __post_init__(self) -> None:
        if self.market_type != "SPOT":
            raise ValueError("This engine is Spot-only; Futures are not supported")
        if self.execution_mode != "PAPER":
            raise ValueError("Only PAPER mode is supported; live execution is disabled")
        if self.exchange != "BINANCE":
            raise ValueError("This build is configured for Binance Spot public market data")
        if not set(self.timeframes).issubset(TIMEFRAMES):
            raise ValueError("Unsupported timeframe")
        if not 0 <= self.min_score <= 100:
            raise ValueError("min_score must be between 0 and 100")
        if self.min_timeframe_alignment < 1 or self.min_timeframe_alignment > len(self.timeframes):
            raise ValueError("Invalid timeframe alignment requirement")


@dataclass
class Signal:
    symbol: str
    status: SignalStatus
    score: float
    grade: str
    price: float
    entry_low: float | None
    entry_high: float | None
    stop_loss: float | None
    targets: list[dict[str, float]]
    target_progress_pct: float
    timeframe_scores: dict[str, float]
    school_scores: dict[str, float]
    aligned_timeframes: int
    reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    invalidation_price: float | None = None
    paper_only: bool = True
    market_type: str = "SPOT"
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol, "status": self.status.value,
            "score": round(self.score, 2), "grade": self.grade,
            "price": self.price, "entry_zone": {"low": self.entry_low, "high": self.entry_high},
            "stop_loss": self.stop_loss, "targets": self.targets,
            "target_progress_pct": round(self.target_progress_pct, 2),
            "timeframe_scores": {k: round(v, 2) for k, v in self.timeframe_scores.items()},
            "school_scores": {k: round(v, 2) for k, v in self.school_scores.items()},
            "aligned_timeframes": self.aligned_timeframes,
            "reasons": self.reasons, "warnings": self.warnings,
            "invalidation_price": self.invalidation_price,
            "paper_only": True, "market_type": "SPOT", "metadata": self.metadata,
        }
