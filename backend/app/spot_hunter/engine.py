from __future__ import annotations

from statistics import mean
from typing import Any

from .indicators import atr, order_book_imbalance
from .detectors import analyze_accumulation, analyze_demand_quality, analyze_momentum, analyze_pre_breakout, analyze_regime, analyze_structure
from .models import Candle, EngineConfig, Signal, SignalStatus
from .schools import analyze_all_schools

SCHOOL_WEIGHTS = {"wyckoff": 0.25, "smc": 0.25, "ict": 0.25, "classical": 0.25}
TF_WEIGHTS = {"1m": 0.05, "5m": 0.10, "15m": 0.20, "1h": 0.25, "4h": 0.25, "1d": 0.15}


class SpotHunterEngine:
    """Confluence-first Binance Spot engine. It contains no order-placement path."""

    def __init__(self, config: EngineConfig | None = None):
        self.config = config or EngineConfig()
        self._tracked: dict[str, dict[str, Any]] = {}

    @staticmethod
    def _normalize(data: dict[str, list[Any]]) -> dict[str, list[Candle]]:
        normalized = {}
        for timeframe, rows in data.items():
            candles = [Candle.from_value(row) for row in rows]
            candles.sort(key=lambda c: c.timestamp)
            by_time = {c.timestamp: c for c in candles}
            normalized[timeframe] = list(by_time.values())
        return normalized

    def analyze(
        self, symbol: str, market_data: dict[str, list[Any]], *,
        order_book: dict | None = None, spread_pct: float | None = None,
        quote_volume_24h: float | None = None,
    ) -> Signal:
        symbol = symbol.upper()
        if not symbol or "/" in symbol or not symbol.endswith("USDT") or symbol.endswith(("PERP", "BULL", "BEAR")):
            raise ValueError("Use a Binance Spot USDT symbol such as BTCUSDT")
        if self.config.market_type != "SPOT" or self.config.execution_mode != "PAPER":
            raise RuntimeError("Safety invariant violated: Spot + Paper only")

        data = self._normalize(market_data)
        timeframe_scores: dict[str, float] = {}
        school_samples: dict[str, list[float]] = {k: [] for k in SCHOOL_WEIGHTS}
        reasons: list[str] = []
        warnings: list[str] = []
        directional: dict[str, bool] = {}
        detector_diagnostics: dict[str, dict[str, Any]] = {}
        price = 0.0
        current_atr = None

        for tf in self.config.timeframes:
            candles = data.get(tf, [])
            if len(candles) < self.config.minimum_candles:
                warnings.append(f"{tf}: insufficient candles ({len(candles)}/{self.config.minimum_candles})")
                continue
            scores, school_reasons = analyze_all_schools(candles)
            structure = analyze_structure(candles)
            accumulation = analyze_accumulation(candles)
            pre_breakout = analyze_pre_breakout(candles)
            demand = analyze_demand_quality(candles, order_book if tf == '15m' else None)
            momentum = analyze_momentum(candles)
            regime = analyze_regime(candles)
            school_composite = sum(scores[k] * SCHOOL_WEIGHTS[k] for k in SCHOOL_WEIGHTS)
            detector_composite = structure['score'] * 0.25 + accumulation['score'] * 0.20 + pre_breakout['score'] * 0.20 + demand['score'] * 0.15 + momentum['score'] * 0.20
            timeframe_scores[tf] = school_composite * 0.70 + detector_composite * 0.30
            detector_diagnostics[tf] = {'structure': structure, 'accumulation': accumulation, 'pre_breakout': pre_breakout, 'demand': demand, 'momentum': momentum, 'regime': regime}
            for detector_name, detector in (('structure', structure), ('accumulation', accumulation), ('pre_breakout', pre_breakout), ('demand', demand), ('momentum', momentum)):
                reasons.extend(f'{tf} [{detector_name}]: {item}' for item in detector.get('events', []))
            for school, value in scores.items():
                school_samples[school].append(value)
            for items in school_reasons.values():
                reasons.extend(f"{tf}: {item}" for item in items)
            last, previous = candles[-1], candles[-2]
            directional[tf] = last.close > previous.close
            if tf == "15m":
                price, current_atr = last.close, atr(candles)

        if price <= 0:
            for tf in ("5m", "1m", "1h", "4h", "1d"):
                if data.get(tf):
                    price = data[tf][-1].close
                    current_atr = atr(data[tf])
                    break
        if price <= 0:
            raise ValueError("No usable Spot candles supplied")

        available_weight = sum(TF_WEIGHTS.get(tf, 0.0) for tf in timeframe_scores)
        score = (
            sum(value * TF_WEIGHTS.get(tf, 0.0) for tf, value in timeframe_scores.items()) / available_weight
            if available_weight else 0.0
        )
        aligned = sum(1 for tf, up in directional.items() if up and timeframe_scores.get(tf, 0) >= 55)
        school_scores = {k: mean(v) if v else 0.0 for k, v in school_samples.items()}
        school_agreement = sum(1 for value in school_scores.values() if value >= 65)
        valid_detector_rows = {
            name: [float(row[name]["score"]) for row in detector_diagnostics.values()
                   if row.get(name, {}).get("valid") and row[name].get("score") is not None]
            for name in ("structure", "accumulation", "pre_breakout", "demand", "momentum")
        }
        detector_averages = {
            name: mean(values) if values else 0.0
            for name, values in valid_detector_rows.items()
        }
        coil_timeframes = [
            tf for tf, row in detector_diagnostics.items()
            if row.get("pre_breakout", {}).get("valid")
            and float(row["pre_breakout"].get("score", 0.0)) >= 55
        ]
        accumulation_timeframes = [
            tf for tf, row in detector_diagnostics.items()
            if row.get("accumulation", {}).get("valid")
            and float(row["accumulation"].get("score", 0.0)) >= 50
        ]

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
                reasons.append("Order book bid-side imbalance supports demand")
            elif imbalance < -0.18:
                score *= 0.88
                warnings.append("Order book is ask-heavy; demand confirmation is weak")

        pre_explosion = (
            school_scores["wyckoff"] >= 65
            and school_scores["smc"] >= 55
            and school_scores["classical"] < 80
            and aligned >= max(2, self.config.min_timeframe_alignment - 1)
            and detector_averages["pre_breakout"] >= 55
            and detector_averages["accumulation"] >= 45
            and detector_averages["demand"] >= 45
            and len(coil_timeframes) >= 2
        )
        entry_ready = (
            score >= self.config.min_score
            and aligned >= self.config.min_timeframe_alignment
            and school_agreement >= 3
            and timeframe_scores.get("15m", 0) >= 75
            and timeframe_scores.get("1h", 0) >= 65
            and detector_averages["structure"] >= 45
            and detector_averages["demand"] >= 50
            and detector_diagnostics.get("15m", {}).get("regime", {}).get("regime") != "HIGH_VOLATILITY"
        )

        stop = entry_low = entry_high = None
        targets: list[dict[str, float]] = []
        if current_atr and current_atr > 0:
            entry_low = max(0.0, price - current_atr * 0.20)
            entry_high = price + current_atr * 0.10
            stop = max(0.0, entry_low - current_atr * self.config.risk_atr_multiple)
            risk = max(price - stop, current_atr)
            for index, multiple in enumerate(self.config.target_r_multiples, 1):
                targets.append({
                    "number": float(index), "price": price + risk * multiple,
                    "r_multiple": float(multiple), "reached": 0.0,
                })
        else:
            warnings.append("ATR unavailable; entry/stop/targets withheld")

        old = self._tracked.get(symbol)
        if old and old.get("stop_loss") is not None and price <= float(old["stop_loss"]):
            status = SignalStatus.INVALIDATED
            warnings.append("Price crossed the active paper stop; prior setup invalidated")
        elif entry_ready:
            status = SignalStatus.ENTRY_READY
        elif pre_explosion and score >= 68:
            status = SignalStatus.PRE_EXPLOSION
        else:
            status = SignalStatus.WATCH

        high_water = max(float(old.get("high_water", price)) if old else price, price)
        progress = 0.0
        if targets and entry_low is not None:
            total = max(targets[-1]["price"] - entry_low, 1e-12)
            progress = max(0.0, min(100.0, (price - entry_low) / total * 100.0))
            for target in targets:
                target["reached"] = 1.0 if high_water >= target["price"] else 0.0

        # Trailing stop is informational/paper-only. It can only move upward.
        trailing_stop = stop
        if old and old.get("trailing_stop") is not None:
            trailing_stop = max(float(old["trailing_stop"]), trailing_stop or 0.0)
        if current_atr and current_atr > 0 and entry_low is not None and high_water >= entry_low + current_atr:
            candidate = high_water - current_atr * 1.5
            if candidate < price:
                trailing_stop = max(trailing_stop or 0.0, candidate)

        self._tracked[symbol] = {
            "high_water": high_water, "last_price": price, "status": status.value,
            "score": score, "entry": entry_low, "stop_loss": stop,
            "trailing_stop": trailing_stop,
            "targets": [item["price"] for item in targets],
            "atr": current_atr,
        }

        if not reasons:
            reasons.append("No decisive structural confirmation; remain on watch")
        if school_agreement < 3:
            warnings.append("Fewer than three of four schools confirm the setup")
        if aligned < self.config.min_timeframe_alignment:
            warnings.append("Multi-timeframe alignment gate not met")
        warnings.append("Score is a confluence index, not a statistically calibrated win probability")

        grade = (
            "ULTRA_GOLD" if score >= self.config.ultra_score else
            "GOLD" if score >= self.config.strong_score else
            "STRONG" if score >= self.config.min_score else "WATCH"
        )
        return Signal(
            symbol=symbol, status=status, score=max(0.0, min(100.0, score)),
            grade=grade, price=price, entry_low=entry_low, entry_high=entry_high,
            stop_loss=trailing_stop, targets=targets, target_progress_pct=progress,
            timeframe_scores=timeframe_scores, school_scores=school_scores,
            aligned_timeframes=aligned, reasons=list(dict.fromkeys(reasons)),
            warnings=list(dict.fromkeys(warnings)), invalidation_price=trailing_stop,
            metadata={
                "exchange": "BINANCE", "market_type": "SPOT", "execution_mode": "PAPER",
                "school_agreement": school_agreement, "order_book_imbalance": imbalance,
                "timeframes_used": list(timeframe_scores),
                "high_water": high_water, "initial_stop": stop,
                "paper_trailing_stop": trailing_stop,
                "detector_diagnostics": detector_diagnostics,
                "detector_averages": detector_averages,
                "pre_explosion_evidence": {
                    "coil_timeframes": coil_timeframes,
                    "accumulation_timeframes": accumulation_timeframes,
                    "required_coil_timeframes": 2,
                    "confirmed": pre_explosion,
                },
                "engine_version": "2.2.0",
            },
        )

    def update_tracking(self, symbol: str, last_price: float) -> dict[str, Any]:
        """Update live target progress and paper trailing stop; never sends orders."""
        if last_price <= 0:
            raise ValueError("last_price must be positive")
        state = self._tracked.get(symbol.upper())
        if not state:
            return {"symbol": symbol.upper(), "tracked": False, "reason": "No prior signal"}
        state["high_water"] = max(float(state["high_water"]), last_price)
        state["last_price"] = last_price
        atr_value = state.get("atr")
        if atr_value and state.get("entry") is not None and state["high_water"] >= float(state["entry"]) + float(atr_value):
            candidate = state["high_water"] - float(atr_value) * 1.5
            if candidate < last_price:
                state["trailing_stop"] = max(float(state.get("trailing_stop") or 0), candidate)
        entry = float(state.get("entry") or last_price)
        targets = state.get("targets", [])
        final_target = float(targets[-1]) if targets else None
        progress = 0.0 if final_target is None or final_target <= entry else max(
            0.0, min(100.0, (last_price-entry)/(final_target-entry)*100.0)
        )
        reached = [i+1 for i, target in enumerate(targets) if state["high_water"] >= float(target)]
        stop = float(state.get("trailing_stop") or 0)
        invalidated = bool(stop and last_price <= stop)
        return {
            "symbol": symbol.upper(), "tracked": True, "last_price": last_price,
            "high_water": state["high_water"], "target_progress_pct": round(progress, 2),
            "targets_reached": reached, "trailing_stop": stop or None,
            "stop_touched": invalidated, "paper_only": True, "market_type": "SPOT",
            "execution": "DISABLED",
        }
