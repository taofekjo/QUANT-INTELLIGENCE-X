from __future__ import annotations

from dataclasses import asdict
from statistics import mean
from typing import Any

from .indicators import atr, order_book_imbalance, volume_ratio
from .models import Candle, EngineConfig, Signal, SignalStatus, TIMEFRAMES
from .schools import analyze_all_schools


SCHOOL_WEIGHTS = {"wyckoff": 0.25, "smc": 0.25, "ict": 0.25, "classical": 0.25}
TF_WEIGHTS = {"1m": 0.05, "5m": 0.10, "15m": 0.20, "1h": 0.25, "4h": 0.25, "1d": 0.15}


class SpotHunterEngine:
    """Confluence-first, Spot-only signal engine. It never submits exchange orders."""

    def __init__(self, config: EngineConfig | None = None):
        self.config = config or EngineConfig()
        self._tracked: dict[str, dict[str, Any]] = {}

    @staticmethod
    def _normalize(data: dict[str, list[Any]]) -> dict[str, list[Candle]]:
        normalized = {}
        for timeframe, rows in data.items():
            candles = [Candle.from_value(row) for row in rows]
            candles.sort(key=lambda c: c.timestamp)
            # Remove duplicate timestamps deterministically.
            by_time = {c.timestamp: c for c in candles}
            normalized[timeframe] = list(by_time.values())
        return normalized

    def analyze(
        self,
        symbol: str,
        market_data: dict[str, list[Any]],
        *,
        order_book: dict | None = None,
        spread_pct: float | None = None,
        quote_volume_24h: float | None = None,
    ) -> Signal:
        if not symbol or "/" in symbol or not symbol.upper().endswith("USDT"):
            raise ValueError("Use a Binance Spot USDT symbol such as BTCUSDT")
        if self.config.market_type != "SPOT" or self.config.execution_mode != "PAPER":
            raise RuntimeError("Safety invariant violated: Spot + Paper only")
        data = self._normalize(market_data)
        timeframe_scores: dict[str, float] = {}
        school_samples: dict[str, list[float]] = {k: [] for k in SCHOOL_WEIGHTS}
        all_reasons: list[str] = []
        warnings: list[str] = []
        directional: dict[str, bool] = {}
        current_price = 0.0
        current_atr = None

        for tf in self.config.timeframes:
            candles = data.get(tf, [])
            if len(candles) < self.config.minimum_candles:
                warnings.append(f"{tf}: insufficient candles ({len(candles)}/{self.config.minimum_candles})")
                continue
            scores, reasons = analyze_all_schools(candles)
            # The four schools are equally weighted; no one school can dominate.
            tf_score = sum(scores[k] * SCHOOL_WEIGHTS[k] for k in SCHOOL_WEIGHTS)
            timeframe_scores[tf] = tf_score
            for school, score in scores.items():
                school_samples[school].append(score)
            for items in reasons.values():
                all_reasons.extend(f"{tf}: {item}" for item in items)
            last, previous = candles[-1], candles[-2]
            directional[tf] = last.close > previous.close
            if tf == "15m":
                current_price = last.close
                current_atr = atr(candles)
        if current_price <= 0:
            # Use the finest available timeframe as a price source.
            for tf in ("5m", "1m", "1h", "4h", "1d"):
                if data.get(tf):
                    current_price = data[tf][-1].close
                    current_atr = atr(data[tf])
                    break
        if current_price <= 0:
            raise ValueError("No usable Spot candles supplied")

        valid_scores = [timeframe_scores[tf] * TF_WEIGHTS.get(tf, 0.0) for tf in timeframe_scores]
        weights = [TF_WEIGHTS.get(tf, 0.0) for tf in timeframe_scores]
        score = sum(valid_scores) / sum(weights) if sum(weights) else 0.0
        aligned = sum(1 for tf, up in directional.items() if up and timeframe_scores.get(tf, 0) >= 55)
        school_scores = {k: mean(v) if v else 0.0 for k, v in school_samples.items()}
        school_agreement = sum(1 for v in school_scores.values() if v >= 65)

        # Quality gates prevent high scores on illiquid or expensive-to-trade pairs.
        if spread_pct is not None and spread_pct > self.config.max_spread_pct:
            warnings.append(f"Spread gate failed: {spread_pct:.3f}% > {self.config.max_spread_pct:.3f}%")
            score *= 0.72
        if quote_volume_24h is not None and quote_volume_24h < self.config.min_quote_volume_usd:
            warnings.append("24h quote-volume gate failed")
            score *= 0.80
        imbalance = order_book_imbalance(order_book)
        if imbalance is not None:
            if imbalance > 0.12:
                score = min(100.0, score + 3.0)
                all_reasons.append("Order book bid-side imbalance supports demand")
            elif imbalance < -0.18:
                score *= 0.88
                warnings.append("Order book is ask-heavy; demand confirmation is weak")

        # Early setup: structure/accumulation is forming, but breakout is not yet confirmed.
        pre_explosion = (
            school_scores.get("wyckoff", 0) >= 65
            and school_scores.get("smc", 0) >= 55
            and (school_scores.get("classical", 0) < 80)
            and aligned >= max(2, self.config.min_timeframe_alignment - 1)
        )
        enough_alignment = aligned >= self.config.min_timeframe_alignment
        strong_schools = school_agreement >= 3
        entry_ready = (
            score >= self.config.min_score and enough_alignment and strong_schools
            and timeframe_scores.get("15m", 0) >= 75
            and timeframe_scores.get("1h", 0) >= 65
        )
        if entry_ready:
            status = SignalStatus.ENTRY_READY
        elif pre_explosion and score >= 68:
            status = SignalStatus.PRE_EXPLOSION
        else:
            status = SignalStatus.WATCH

        grade = "ULTRA_GOLD" if score >= self.config.ultra_score else (
            "GOLD" if score >= self.config.strong_score else (
                "STRONG" if score >= self.config.min_score else "WATCH"
            )
        )
        stop = entry_low = entry_high = None
        targets: list[dict[str, float]] = []
        if current_atr and current_atr > 0:
            entry_low = max(0.0, current_price - current_atr * 0.20)
            entry_high = current_price + current_atr * 0.10
            stop = max(0.0, entry_low - current_atr * self.config.risk_atr_multiple)
            risk = max(current_price-stop, current_atr)
            for index, multiple in enumerate(self.config.target_r_multiples, 1):
                targets.append({"number": float(index), "price": current_price + risk*multiple,
                                "r_multiple": float(multiple), "reached": 0.0})
        if not targets:
            warnings.append("ATR unavailable; entry/stop/targets withheld")

        # Tracking is advisory and only updates when the caller supplies new market snapshots.
        previous_track = self._tracked.get(symbol, {})
        high_water = max(float(previous_track.get("high_water", current_price)), current_price)
        progress = 0.0
        if targets:
            first_distance = targets[-1]["price"] - current_price
            total_distance = max(targets[-1]["price"] - (entry_low or current_price), 1e-12)
            progress = max(0.0, min(100.0, (high_water-(entry_low or current_price))/total_distance*100))
            for target in targets:
                target["reached"] = 1.0 if high_water >= target["price"] else 0.0
        invalidation = stop
        self._tracked[symbol] = {
            "high_water": high_water, "last_price": current_price,
            "status": status.value, "score": score,
        }
        if len(all_reasons) == 0:
            all_reasons.append("No decisive structural confirmation; remain on watch")
        if school_agreement < 3:
            warnings.append("Fewer than three of four schools confirm the setup")
        if aligned < self.config.min_timeframe_alignment:
            warnings.append("Multi-timeframe alignment gate not met")
        warnings.append("Score is a confluence index, not a statistically calibrated win probability")
        return Signal(
            symbol=symbol.upper(), status=status, score=max(0.0, min(100.0, score)),
            grade=grade, price=current_price, entry_low=entry_low, entry_high=entry_high,
            stop_loss=stop, targets=targets, target_progress_pct=progress,
            timeframe_scores=timeframe_scores, school_scores=school_scores,
            aligned_timeframes=aligned, reasons=list(dict.fromkeys(all_reasons)),
            warnings=list(dict.fromkeys(warnings)), invalidation_price=invalidation,
            metadata={"exchange": "BINANCE", "market_type": "SPOT", "execution_mode": "PAPER",
                      "school_agreement": school_agreement, "order_book_imbalance": imbalance,
                      "timeframes_used": list(timeframe_scores)},
        )

    def update_tracking(self, symbol: str, last_price: float) -> dict[str, Any]:
        """Update target progress and a paper trailing stop; never sends an order."""
        if last_price <= 0:
            raise ValueError("last_price must be positive")
        state = self._tracked.get(symbol)
        if not state:
            return {"symbol": symbol, "tracked": False, "reason": "No prior signal"}
        state["high_water"] = max(float(state["high_water"]), last_price)
        state["last_price"] = last_price
        return {"symbol": symbol, "tracked": True, "last_price": last_price,
                "high_water": state["high_water"], "paper_only": True,
                "market_type": "SPOT",
                "note": "Trailing-stop calculation is attached to the next full signal refresh."}
