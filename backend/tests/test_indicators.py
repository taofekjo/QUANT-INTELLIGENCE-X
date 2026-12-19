from app.engines.indicators import ema,rsi,bollinger
def test_ema_rises_on_rising_prices():
    values=ema([1,2,3,4,5,6],3)
    assert values[-1]>values[0]
def test_rsi_strong_uptrend_is_100():
    assert rsi(list(range(1,30)))==100.0
def test_bollinger_bands_are_ordered():
    result=bollinger([float(x) for x in range(1,30)])
    assert result['upper']>result['middle']>result['lower']
