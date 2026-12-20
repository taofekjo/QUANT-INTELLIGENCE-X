from __future__ import annotations

from statistics import mean
from .models import Candle
from .indicators import ema, rsi, atr, macd_histogram, vwap, volume_ratio, pivots


def _clamp(value: float) -> float:
    return max(0.0, min(100.0, value))


def _range_position(c: Candle, prior_high: float, prior_low: float) -> float:
    span = max(prior_high-prior_low, 1e-12)
    return (c.close-prior_low)/span


def analyze_wyckoff(candles: list[Candle]) -> tuple[float, list[str]]:
    reasons: list[str] = []
    if len(candles) < 35:
        return 0.0, reasons
    current = candles[-1]
    sample = candles[-21:-1]
    support = min(c.low for c in sample)
    resistance = max(c.high for c in sample)
    vol = volume_ratio(candles)
    score = 35.0
    # Spring: sweep below range support followed by a close back inside.
    if current.low < support and current.close > support:
        score += 30; reasons.append("Wyckoff Spring / reclaim of range support")
    # SOS: decisive close above range resistance with expanding volume.
    if current.close > resistance and vol is not None and vol >= 1.5:
        score += 30; reasons.append("Sign of Strength above range with volume expansion")
    # LPS: successful retest of former resistance/support zone.
    if len(candles) >= 3 and candles[-2].close > resistance * 0.995 and current.low <= resistance * 1.01 and current.close >= resistance:
        score += 15; reasons.append("Last Point of Support retest")
    if vol is not None and vol >= 1.2:
        score += 5
    return _clamp(score), reasons


def analyze_smc(candles: list[Candle]) -> tuple[float, list[str]]:
    reasons: list[str] = []
    if len(candles) < 35:
        return 0.0, reasons
    c = candles[-1]
    prior = candles[-21:-1]
    swing_high = max(x.high for x in prior)
    swing_low = min(x.low for x in prior)
    score = 30.0
    if c.low < swing_low and c.close > swing_low:
        score += 25; reasons.append("Sell-side liquidity sweep and reclaim")
    if c.close > swing_high:
        score += 25; reasons.append("Bullish break of structure (BOS)")
    # Bullish FVG: candle[-3].high < current candle[-1].low.
    if len(candles) >= 3 and candles[-3].high < c.low:
        gap = (c.low-candles[-3].high)/c.close
        if gap > 0.001:
            score += 10; reasons.append("Bullish fair value gap detected")
    # Recent bearish candle as a potential demand/order-block origin.
    for x in reversed(candles[-6:-1]):
        if x.close < x.open and c.close > x.high:
            score += 10; reasons.append("Bullish order-block displacement"); break
    return _clamp(score), reasons


def analyze_ict(candles: list[Candle]) -> tuple[float, list[str]]:
    reasons: list[str] = []
    if len(candles) < 35:
        return 0.0, reasons
    c = candles[-1]
    prior = candles[-21:-1]
    hi, lo = max(x.high for x in prior), min(x.low for x in prior)
    position = _range_position(c, hi, lo)
    score = 30.0
    if position <= 0.45:
        score += 15; reasons.append("Price in discount half of recent dealing range")
    if c.close > hi and (c.close-c.open) > (c.high-c.low)*0.55:
        score += 25; reasons.append("Bullish displacement through local liquidity")
    if c.low < lo and c.close > lo:
        score += 20; reasons.append("Liquidity raid followed by bullish reclaim")
    # A close above midpoint with a strong body supports directional intent.
    if position > 0.5 and c.close > c.open and (c.close-c.open) > (c.high-c.low)*0.4:
        score += 10; reasons.append("Bullish delivery candle")
    return _clamp(score), reasons


def analyze_classical(candles: list[Candle]) -> tuple[float, list[str]]:
    reasons: list[str] = []
    closes = [c.close for c in candles]
    if len(candles) < 35:
        return 0.0, reasons
    c = candles[-1]
    e20, e50 = ema(closes, 20), ema(closes, 50)
    strength, momentum = rsi(closes), macd_histogram(closes)
    typical_vwap, vol = vwap(candles), volume_ratio(candles)
    levels = pivots(candles)
    score = 25.0
    if e20 is not None and e50 is not None and c.close > e20 > e50:
        score += 20; reasons.append("Bullish EMA20/EMA50 trend alignment")
    if strength is not None and 52 <= strength <= 72:
        score += 15; reasons.append("RSI bullish without extreme overbought reading")
    if momentum is not None and momentum > 0:
        score += 15; reasons.append("Positive MACD histogram")
    if typical_vwap is not None and c.close > typical_vwap:
        score += 10; reasons.append("Price holding above VWAP")
    if vol is not None and vol >= 1.5:
        score += 10; reasons.append("Volume expansion")
    if levels is not None and c.close > levels[0]:
        score += 10; reasons.append("Close above recent resistance")
    return _clamp(score), reasons


def analyze_all_schools(candles: list[Candle]) -> tuple[dict[str, float], dict[str, list[str]]]:
    results = {
        "wyckoff": analyze_wyckoff(candles),
        "smc": analyze_smc(candles),
        "ict": analyze_ict(candles),
        "classical": analyze_classical(candles),
    }
    return ({name: score for name, (score, _) in results.items()},
            {name: reasons for name, (_, reasons) in results.items()})
