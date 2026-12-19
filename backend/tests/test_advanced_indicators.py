from app.engines.advanced import vwap,obv,volume_profile,stochastic,directional_index
def candles(n=40):
 return [{'open':10+i,'high':12+i,'low':9+i,'close':11+i,'volume':100+i,'quote_volume':1100+i*11} for i in range(n)]
def test_vwap_is_positive():
 assert vwap(candles())['vwap']>0
def test_obv_tracks_trend():
 assert obv(candles())['obv']>0
def test_volume_profile_has_poc():
 assert volume_profile(candles())['poc'] is not None
def test_stochastic_is_bounded():
 assert 0<=stochastic(candles())['k']<=100
def test_directional_index_has_direction():
 assert directional_index(candles())['plus_di']>0
