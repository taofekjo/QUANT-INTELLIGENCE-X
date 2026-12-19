from app.engines.advanced import smart_money,supertrend
def test_smart_money_returns_structure_and_gaps():
 c=[{'open':10+i,'high':12+i,'low':9+i,'close':11+i,'volume':100} for i in range(50)]
 r=smart_money(c)
 assert r['structure_break'] in ['BULLISH','BEARISH','NONE']
 assert 'recent_fair_value_gaps' in r
def test_supertrend_returns_direction():
 c=[{'open':10+i,'high':12+i,'low':9+i,'close':11+i,'volume':100} for i in range(30)]
 assert supertrend(c)['direction'] in ['BULLISH','BEARISH']
