from __future__ import annotations

from math import isfinite
from statistics import mean, pstdev
from typing import Any

from .models import Candle


def _clamp(x: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, x))


def _mean_range(rows: list[Candle]) -> float:
    return mean(max(c.high - c.low, 0.0) for c in rows) if rows else 0.0


def _body(c: Candle) -> float:
    return abs(c.close - c.open)


def _volume_ratio(rows: list[Candle], lookback: int = 20) -> float | None:
    if len(rows) < lookback + 1:
        return None
    baseline = mean(c.volume for c in rows[-lookback-1:-1])
    return rows[-1].volume / baseline if baseline > 0 else None


def _swing_points(rows: list[Candle], left: int = 2, right: int = 2) -> tuple[list[tuple[int, float]], list[tuple[int, float]]]:
    highs, lows = [], []
    for i in range(left, len(rows) - right):
        window = rows[i-left:i+right+1]
        if rows[i].high == max(x.high for x in window) and sum(x.high == rows[i].high for x in window) == 1:
            highs.append((i, rows[i].high))
        if rows[i].low == min(x.low for x in window) and sum(x.low == rows[i].low for x in window) == 1:
            lows.append((i, rows[i].low))
    return highs, lows


def analyze_structure(rows: list[Candle]) -> dict[str, Any]:
    """Causal swing/BOS/CHoCH, liquidity and fair-value-gap analysis."""
    if len(rows) < 30:
        return {"score": 0.0, "events": [], "bias": "UNKNOWN", "valid": False}
    highs, lows = _swing_points(rows[:-1])
    current = rows[-1]
    events: list[str] = []
    score = 20.0
    last_high = highs[-1][1] if highs else max(c.high for c in rows[-21:-1])
    last_low = lows[-1][1] if lows else min(c.low for c in rows[-21:-1])
    prev_high = highs[-2][1] if len(highs) > 1 else last_high
    prev_low = lows[-2][1] if len(lows) > 1 else last_low
    bullish_structure = last_high > prev_high and last_low > prev_low
    bearish_structure = last_high < prev_high and last_low < prev_low
    if current.close > last_high:
        score += 30
        events.append("Bullish break of confirmed swing structure")
    elif current.low < last_low and current.close > last_low:
        score += 24
        events.append("Sell-side liquidity sweep with reclaim")
    if bullish_structure:
        score += 18
        events.append("Higher-high / higher-low structure")
    if bearish_structure:
        score -= 15
        events.append("Lower-high / lower-low structure")
    if len(rows) >= 3 and rows[-3].high < current.low:
        score += 12
        events.append("Bullish three-candle fair-value gap")
    if len(rows) >= 3 and rows[-3].low > current.high:
        score -= 12
        events.append("Bearish fair-value gap overhead pressure")
    return {
        "score": _clamp(score), "events": events,
        "bias": "BULLISH" if score >= 55 else "BEARISH" if score <= 25 else "NEUTRAL",
        "last_swing_high": last_high, "last_swing_low": last_low, "valid": True,
    }


def analyze_accumulation(rows: list[Candle]) -> dict[str, Any]:
    """Wyckoff-inspired range compression, volume dry-up and spring diagnostics."""
    if len(rows) < 45:
        return {"score": 0.0, "events": [], "valid": False}
    base, recent = rows[-41:-11], rows[-11:-1]
    base_range = _mean_range(base)
    recent_range = _mean_range(recent)
    if base_range <= 0:
        return {"score": 0.0, "events": [], "valid": False}
    compression = recent_range / base_range
    base_vol = mean(c.volume for c in base)
    recent_vol = mean(c.volume for c in recent)
    vol_ratio = recent_vol / base_vol if base_vol > 0 else 1.0
    support = min(c.low for c in base)
    resistance = max(c.high for c in base)
    c = rows[-1]
    score, events = 25.0, []
    if compression < 0.72:
        score += 25
        events.append("Volatility contraction inside a defined base")
    if vol_ratio < 0.82:
        score += 15
        events.append("Volume dry-up during consolidation")
    if c.low < min(x.low for x in recent) and c.close > min(x.low for x in recent):
        score += 18
        events.append("Potential spring: sweep and reclaim")
    if c.close > resistance and c.volume >= base_vol * 1.35:
        score += 22
        events.append("Sign of strength: range escape with demand")
    return {
        "score": _clamp(score), "events": events, "compression_ratio": compression,
        "consolidation_volume_ratio": vol_ratio, "support": support,
        "resistance": resistance, "valid": True,
    }


def analyze_pre_breakout(rows: list[Candle]) -> dict[str, Any]:
    """Detect a pre-breakout coil without treating a breakout as already confirmed."""
    if len(rows) < 50:
        return {"score": 0.0, "events": [], "valid": False}
    ranges = [max(c.high - c.low, 0.0) for c in rows[-31:-1]]
    recent = mean(ranges[-8:])
    baseline = mean(ranges[:-8])
    compression = recent / baseline if baseline > 0 else 1.0
    highs = [c.high for c in rows[-21:-1]]
    lows = [c.low for c in rows[-21:-1]]
    ceiling, floor = max(highs), min(lows)
    c = rows[-1]
    position = (c.close - floor) / max(ceiling - floor, 1e-12)
    vr = _volume_ratio(rows)
    score, events = 20.0, []
    if compression < 0.68:
        score += 28
        events.append("Range compression / volatility coil")
    if 0.72 <= position <= 1.05:
        score += 15
        events.append("Price coiling near range resistance")
    if vr is not None and vr < 0.85:
        score += 12
        events.append("Quiet volume before potential expansion")
    if vr is not None and vr >= 1.8 and c.close > ceiling:
        score += 25
        events.append("Breakout confirmation with volume expansion")
    elif c.close > ceiling:
        score += 12
        events.append("Resistance breached; volume confirmation pending")
    # Penalize a large bearish rejection at the ceiling.
    upper_wick = c.high - max(c.open, c.close)
    if c.high >= ceiling * 0.998 and upper_wick > _body(c) * 1.5 and c.close < c.open:
        score -= 18
        events.append("Supply rejection at resistance")
    return {
        "score": _clamp(score), "events": events, "range_compression": compression,
        "resistance": ceiling, "support": floor, "range_position": position,
        "volume_ratio": vr, "valid": True,
    }


def analyze_demand_quality(rows: list[Candle], order_book: dict | None = None) -> dict[str, Any]:
    """Demand quality combines candle displacement, volume and visible depth balance."""
    if len(rows) < 25:
        return {"score": 0.0, "events": [], "valid": False}
    c = rows[-1]
    avg_range = _mean_range(rows[-21:-1])
    vr = _volume_ratio(rows)
    score, events = 30.0, []
    displacement = (c.close - c.open) / max(c.high - c.low, 1e-12)
    if displacement > 0.65 and c.close > c.open:
        score += 22
        events.append("Bullish displacement candle closing near its high")
    if vr is not None and vr >= 1.5 and c.close > c.open:
        score += 20
        events.append("Demand-backed volume expansion")
    if avg_range > 0 and c.high - c.low > avg_range * 1.6 and c.close > c.open:
        score += 12
        events.append("Range expansion in bullish direction")
    imbalance = None
    if order_book:
        bids = sum(float(x[1]) for x in order_book.get("bids", [])[:10])
        asks = sum(float(x[1]) for x in order_book.get("asks", [])[:10])
        if bids + asks > 0:
            imbalance = (bids - asks) / (bids + asks)
            if imbalance > 0.18:
                score += 12
                events.append("Visible bid depth exceeds ask depth")
            elif imbalance < -0.2:
                score -= 15
                events.append("Visible ask depth dominates bid depth")
    return {"score": _clamp(score), "events": events, "volume_ratio": vr,
            "book_imbalance": imbalance, "valid": True}


def analyze_regime(rows: list[Candle]) -> dict[str, Any]:
    """Classify trend/range/volatile conditions to contextualize other engines."""
    if len(rows) < 35:
        return {"regime": "UNKNOWN", "trend_strength": 0.0, "volatility_ratio": None}
    closes = [c.close for c in rows]
    fast = sum(closes[-20:]) / 20
    slow = sum(closes[-35:]) / 35
    ranges = [c.high - c.low for c in rows[-30:]]
    short_vol = mean(ranges[-7:])
    long_vol = mean(ranges)
    vr = short_vol / long_vol if long_vol > 0 else 1.0
    trend = abs(fast - slow) / max(closes[-1], 1e-12) * 10000
    regime = "TRENDING" if trend > 18 else "RANGING"
    if vr > 1.8:
        regime = "HIGH_VOLATILITY"
    return {"regime": regime, "trend_strength": trend, "volatility_ratio": vr}


def analyze_momentum(rows: list[Candle]) -> dict[str, Any]:
    """Momentum quality from RSI, EMA slope, candle returns and relative volume."""
    if len(rows) < 35:
        return {"score": 0.0, "events": [], "valid": False}
    closes = [c.close for c in rows]
    changes = [closes[i] - closes[i-1] for i in range(1, len(closes))]
    gains = [max(x, 0.0) for x in changes[-14:]]
    losses = [max(-x, 0.0) for x in changes[-14:]]
    avg_gain, avg_loss = mean(gains), mean(losses)
    rsi = 100.0 if avg_loss == 0 else 100.0 - 100.0 / (1.0 + avg_gain / max(avg_loss, 1e-12))
    ema_fast = closes[-1]
    alpha_fast = 2.0 / 10.0
    for value in closes[-35:-1]:
        ema_fast = value * alpha_fast + ema_fast * (1.0-alpha_fast)
    ema_slow = closes[-1]
    alpha_slow = 2.0 / 22.0
    for value in closes[-60:-1]:
        ema_slow = value * alpha_slow + ema_slow * (1.0-alpha_slow)
    vr = _volume_ratio(rows)
    score, events = 35.0, []
    if 52 <= rsi <= 68:
        score += 20
        events.append("Bullish RSI momentum without extreme overbought pressure")
    elif rsi > 72:
        score -= 12
        events.append("Momentum is extended; overbought chase risk")
    elif rsi < 38:
        score -= 10
        events.append("Weak RSI momentum")
    if ema_fast > ema_slow:
        score += 18
        events.append("Fast EMA is above slow EMA")
    else:
        score -= 8
    if len(changes) >= 5 and sum(changes[-5:]) > 0:
        score += 12
        events.append("Positive five-candle price momentum")
    if vr is not None and 1.15 <= vr <= 3.5 and changes[-1] > 0:
        score += 15
        events.append("Rising price supported by healthy relative volume")
    return {"score": _clamp(score), "events": events, "rsi_14": round(rsi, 2),
            "volume_ratio": vr, "ema_fast": ema_fast, "ema_slow": ema_slow, "valid": True}
