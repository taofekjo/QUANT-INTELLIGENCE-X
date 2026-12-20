from __future__ import annotations

import pytest

from app.spot_hunter import Candle, EngineConfig, SignalStatus, SpotHunterEngine


def candles(n=120, trend=True):
    rows = []
    price = 100.0
    for i in range(n):
        previous = price
        price = previous * (1.002 if trend else 0.999)
        rows.append({"timestamp": i * 60_000, "open": previous, "high": max(previous, price)*1.002,
                     "low": min(previous, price)*0.998, "close": price, "volume": 1000 + i*3})
    return rows


def test_engine_is_spot_paper_only():
    with pytest.raises(ValueError):
        EngineConfig(market_type="FUTURES")
    with pytest.raises(ValueError):
        EngineConfig(execution_mode="LIVE")


def test_candle_validation_rejects_bad_ohlc():
    with pytest.raises(ValueError):
        Candle.from_value({"timestamp": 1, "open": 10, "high": 9, "low": 8, "close": 9, "volume": 1})


def test_analyze_returns_structured_signal():
    data = {tf: candles() for tf in ("1m", "5m", "15m", "1h", "4h", "1d")}
    signal = SpotHunterEngine().analyze("BTCUSDT", data, spread_pct=0.05, quote_volume_24h=10_000_000)
    assert signal.market_type == "SPOT"
    assert signal.paper_only is True
    assert 0 <= signal.score <= 100
    assert set(signal.school_scores) == {"wyckoff", "smc", "ict", "classical"}
    assert signal.status in set(SignalStatus)
    assert len(signal.targets) == 3


def test_tracker_updates_progress_and_paper_trailing_stop():
    engine = SpotHunterEngine()
    data = {tf: candles() for tf in ("1m", "5m", "15m", "1h", "4h", "1d")}
    signal = engine.analyze("BTCUSDT", data)
    tracking = engine.update_tracking("BTCUSDT", signal.price * 1.04)
    assert tracking["tracked"] is True
    assert tracking["paper_only"] is True
    assert tracking["execution"] == "DISABLED"
    assert 0 <= tracking["target_progress_pct"] <= 100
    assert isinstance(tracking["targets_reached"], list)


def test_tracker_never_claims_execution_without_signal():
    engine = SpotHunterEngine()
    assert engine.update_tracking("BTCUSDT", 100)["tracked"] is False


def test_symbol_must_be_spot_usdt():
    with pytest.raises(ValueError):
        SpotHunterEngine().analyze("BTCUSDT-PERP", {"15m": candles()})


def test_dedicated_detection_layers_return_diagnostics():
    from app.spot_hunter.detectors import (
        analyze_accumulation, analyze_demand_quality, analyze_pre_breakout,
        analyze_regime, analyze_structure,
    )
    rows = [Candle.from_value(x) for x in candles(140)]
    structure = analyze_structure(rows)
    accumulation = analyze_accumulation(rows)
    coil = analyze_pre_breakout(rows)
    demand = analyze_demand_quality(rows)
    regime = analyze_regime(rows)
    assert structure["valid"] and 0 <= structure["score"] <= 100
    assert accumulation["valid"] and 0 <= accumulation["score"] <= 100
    assert coil["valid"] and 0 <= coil["score"] <= 100
    assert demand["valid"] and 0 <= demand["score"] <= 100
    assert regime["regime"] in {"TRENDING", "RANGING", "HIGH_VOLATILITY"}


def test_engine_exposes_detector_diagnostics_not_only_signal_score():
    data = {tf: candles(140) for tf in ("1m", "5m", "15m", "1h", "4h", "1d")}
    signal = SpotHunterEngine().analyze("BTCUSDT", data)
    diagnostics = signal.metadata["detector_diagnostics"]
    assert "15m" in diagnostics
    assert {"structure", "accumulation", "pre_breakout", "demand", "regime"} <= set(diagnostics["15m"])
    assert signal.metadata["engine_version"] == "2.1.0"
    assert set(signal.metadata["detector_averages"]) == {"structure", "accumulation", "pre_breakout", "demand"}
    evidence = signal.metadata["pre_explosion_evidence"]
    assert isinstance(evidence["coil_timeframes"], list)
    assert evidence["required_coil_timeframes"] == 2
    assert isinstance(evidence["confirmed"], bool)
    if signal.status == SignalStatus.PRE_EXPLOSION:
        assert evidence["confirmed"] is True
