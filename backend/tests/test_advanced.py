from app.engines.advanced import order_flow,liquidity,structure,risk_plan,backtest,multi_timeframe
def test_order_flow_buy_dominance():
 r=order_flow([{'quote':100,'buyer_is_maker':False},{'quote':40,'buyer_is_maker':True}])
 assert r['delta']==60 and r['imbalance']>0
def test_liquidity_depth_imbalance():
 r=liquidity({'bids':[['10','5']], 'asks':[['11','2']]})
 assert r['imbalance']>0 and r['spread_pct']>0
def test_risk_quantity_matches_budget():
 r=risk_plan(100,95,20)
 assert r['quantity']==4 and r['mode']=='PAPER_ONLY'
def test_structure_detects_bos():
 c=[{'high':10+i*.1,'low':8+i*.1,'close':9+i*.1} for i in range(30)]
 c[-1]['close']=20
 assert structure(c)['break_of_structure']=='BULLISH'
def test_backtest_paper_only():
 c=[{'close':float(x)} for x in range(1,120)]
 r=backtest(c)
 assert r['mode']=='PAPER_ONLY' and 'win_rate_pct' in r
def test_mtf_alignment():
 c=[{'close':float(x)} for x in range(1,130)]
 assert multi_timeframe({'1h':c})['alignment']=='BULLISH'
