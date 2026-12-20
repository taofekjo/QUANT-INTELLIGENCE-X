from __future__ import annotations

from math import isfinite
from statistics import mean
from .models import Candle


def ema(values: list[float], period: int) -> float | None:
    if period <= 0 or len(values) < period:
        return None
    alpha = 2.0 / (period + 1.0)
    result = mean(values[:period])
    for value in values[period:]:
        result = alpha * value + (1.0 - alpha) * result
    return result


def rsi(values: list[float], period: int = 14) -> float | None:
    if len(values) < period + 1:
        return None
    gains, losses = [], []
    for a, b in zip(values[-period-1:-1], values[-period:]):
        delta = b - a
        gains.append(max(delta, 0.0))
        losses.append(max(-delta, 0.0))
    avg_gain, avg_loss = mean(gains), mean(losses)
    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0
    return 100.0 - 100.0 / (1.0 + avg_gain / avg_loss)


def atr(candles: list[Candle], period: int = 14) -> float | None:
    if len(candles) < period + 1:
        return None
    trs = []
    for previous, current in zip(candles[-period-1:-1], candles[-period:]):
        trs.append(max(current.high-current.low,
                       abs(current.high-previous.close),
                       abs(current.low-previous.close)))
    return mean(trs)


def macd_histogram(values: list[float]) -> float | None:
    if len(values) < 35:
        return None
    # Compute aligned EMA series to avoid comparing differently seeded endpoints.
    def series(period: int) -> list[float]:
        alpha = 2.0 / (period + 1.0)
        out = [mean(values[:period])]
        for value in values[period:]:
            out.append(alpha * value + (1-alpha) * out[-1])
        return out
    fast, slow = series(12), series(26)
    offset = len(fast) - len(slow)
    line = [fast[i+offset] - slow[i] for i in range(len(slow))]
    if len(line) < 9:
        return None
    signal = ema(line, 9)
    return None if signal is None else line[-1] - signal


def vwap(candles: list[Candle], period: int = 20) -> float | None:
    sample = candles[-period:]
    total = sum(c.volume for c in sample)
    if total <= 0:
        return None
    return sum(((c.high+c.low+c.close)/3.0)*c.volume for c in sample) / total


def volume_ratio(candles: list[Candle], period: int = 20) -> float | None:
    if len(candles) < period + 1:
        return None
    baseline = mean(c.volume for c in candles[-period-1:-1])
    return None if baseline <= 0 else candles[-1].volume / baseline


def order_book_imbalance(book: dict | None) -> float | None:
    if not book:
        return None
    bids = book.get("bids", [])
    asks = book.get("asks", [])
    bid_qty = sum(float(x[1]) for x in bids[:10])
    ask_qty = sum(float(x[1]) for x in asks[:10])
    total = bid_qty + ask_qty
    return None if total <= 0 else (bid_qty - ask_qty) / total


def pivots(candles: list[Candle], lookback: int = 20) -> tuple[float, float] | None:
    if len(candles) < lookback + 1:
        return None
    sample = candles[-lookback-1:-1]
    return max(c.high for c in sample), min(c.low for c in sample)


def safe_pct(numerator: float, denominator: float) -> float:
    if denominator == 0 or not isfinite(denominator):
        return 0.0
    return 100.0 * numerator / denominator
