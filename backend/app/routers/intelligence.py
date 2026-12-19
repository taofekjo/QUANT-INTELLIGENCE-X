from fastapi import APIRouter,HTTPException,Query
from app.services.market_data import MarketData
from app.engines.advanced import order_flow,liquidity,derivatives,structure,multi_timeframe,regime,technical,risk_plan,backtest
from app.engines.pre_explosion import analyze
router=APIRouter(prefix='/intelligence',tags=['Intelligence engines'])
svc=MarketData()
def fail(e): return HTTPException(502,'Market data unavailable: '+type(e).__name__)
@router.get('/technical')
async def technical_view(symbol:str='BTCUSDT',market:str=Query('spot',pattern='^(spot|futures)$'),interval:str='15m'):
 try:return technical(await svc.klines(symbol.upper(),interval,market,200))
 except Exception as e:raise fail(e)
@router.get('/order-flow')
async def flow(symbol:str='BTCUSDT',market:str=Query('spot',pattern='^(spot|futures)$')):
 try:return order_flow(await svc.trades(symbol.upper(),market))
 except Exception as e:raise fail(e)
@router.get('/liquidity')
async def liquidity_view(symbol:str='BTCUSDT',market:str=Query('spot',pattern='^(spot|futures)$')):
 try:return liquidity(await svc.depth(symbol.upper(),market))
 except Exception as e:raise fail(e)
@router.get('/derivatives')
async def derivatives_view(symbol:str='BTCUSDT'):
 try:return derivatives(**(lambda d:{'oi':d['open_interest'],'funding':d['funding']})(await svc.derivatives(symbol.upper())))
 except Exception as e:raise fail(e)
@router.get('/structure')
async def structure_view(symbol:str='BTCUSDT',market:str=Query('spot',pattern='^(spot|futures)$'),interval:str='1h'):
 try:return structure(await svc.klines(symbol.upper(),interval,market,200))
 except Exception as e:raise fail(e)
@router.get('/regime')
async def regime_view(symbol:str='BTCUSDT',market:str=Query('spot',pattern='^(spot|futures)$'),interval:str='1h'):
 try:return regime(await svc.klines(symbol.upper(),interval,market,200))
 except Exception as e:raise fail(e)
@router.get('/multi-timeframe')
async def mtf(symbol:str='BTCUSDT',market:str=Query('spot',pattern='^(spot|futures)$')):
 try:
  frames={}
  for tf in ['5m','15m','1h','4h','1d']:frames[tf]=await svc.klines(symbol.upper(),tf,market,120)
  return multi_timeframe(frames)
 except Exception as e:raise fail(e)
@router.get('/pre-explosion')
async def pre(symbol:str='BTCUSDT',market:str=Query('spot',pattern='^(spot|futures)$'),interval:str='15m'):
 try:return analyze(await svc.klines(symbol.upper(),interval,market,200),symbol.upper(),market,interval)
 except Exception as e:raise fail(e)
@router.get('/symbols')
async def symbols(market:str=Query('spot',pattern='^(spot|futures)$')):
 try:return {'market':market,'symbols':await svc.exchange_symbols(market)}
 except Exception as e:raise fail(e)
@router.get('/backtest')
async def backtest_view(symbol:str='BTCUSDT',market:str=Query('spot',pattern='^(spot|futures)$'),interval:str='1h',fast:int=Query(9,ge=2,le=50),slow:int=Query(21,ge=5,le=200),fee_bps:float=Query(10,ge=0,le=100)):
 if fast>=slow:raise HTTPException(422,'fast must be less than slow')
 try:return backtest(await svc.klines(symbol.upper(),interval,market,500),fast,slow,fee_bps)
 except Exception as e:raise fail(e)
@router.get('/risk-plan')
def risk(entry:float,stop:float,risk_usd:float): 
 try:return risk_plan(entry,stop,risk_usd)
 except ValueError as e:raise HTTPException(422,str(e))
