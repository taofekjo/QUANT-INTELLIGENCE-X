from app.main import analyze, structure, risk_plan
def sample(n=260):
    rows=[]
    p=100
    for i in range(n):
        o=p; p+=0.12 if i%7 else -0.04
        rows.append({"time":i,"open":o,"high":p+0.3,"low":o-0.2,"close":p,"volume":100+i%9,"quote_volume":10000,"trades":5,"taker_buy_base":55,"taker_buy_quote":5500})
    return rows
def test_technical_engine_returns_real_metrics():
    a=analyze(sample())
    assert 0<=a["score"]<=100 and a["rsi_14"] is not None
    assert a["ema_9"]>0 and a["atr_14"]>0 and "macd" in a
def test_structure_engine_returns_detection_fields():
    s=structure(sample())
    assert "recent_fair_value_gaps" in s and "order_blocks" in s
def test_no_probability_claim():
    assert analyze(sample())["score_type"]=="heuristic_evidence_score_not_probability"
