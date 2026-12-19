from fastapi import APIRouter,HTTPException,Query
from app.services.market_data import MarketData
from app.engines.advanced import order_flow,liquidity,derivatives,structure,multi_timeframe,regime,technical,risk_plan,backtest,explain_pre_explosion,whale_prints,smart_money
from app.engines.pre_explosion import analyze
router=APIRouter(prefix='/intelligence',tags=['Intelligence engines']);svc=MarketData()
def fail(e):return HTTPException(502,'Market data unavailable: '+type(e).__name__)
@router.get('/technical')
async def technical_view(symbol:str='BTCUSDT',market:str=Query('spot',pattern='^(spot|futures)$'),interval:str='15m'):
 try:return technical(await svc.klines(symbol.upper(),interval,market,200))
 except Exception as e:raise fail(e)
@router.get('/order-flow')
async def flow(symbol:str='BTCUSDT',market:str=Query('spot',pattern='^(spot|futures)$')):
 try:return order_flow(await svc.trades(symbol.upper(),market))
 except Exception as e:raise fail(e)
@router.get('/whales')
async def whales(symbol:str='BTCUSDT',market:str=Query('spot',pattern='^(spot|futures)$'),minimum_quote:float=Query(100000,gt=0)):
 try:return whale_prints(await svc.trades(symbol.upper(),market),minimum_quote)
 except Exception as e:raise fail(e)
@router.get('/liquidity')
async def liquidity_view(symbol:str='BTCUSDT',market:str=Query('spot',pattern='^(spot|futures)$')):
 try:return liquidity(await svc.depth(symbol.upper(),market))
 except Exception as e:raise fail(e)
@router.get('/derivatives')
async def derivatives_view(symbol:str='BTCUSDT'):
 try:
  d=await svc.derivatives(symbol.upper());return derivatives(d['open_interest'],d['funding'],d.get('open_interest_history'),d.get('global_long_short'),d.get('taker_ratio'))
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
@router.get('/explain')
async def explain(symbol:str='BTCUSDT',market:str=Query('spot',pattern='^(spot|futures)$'),interval:str='15m'):
 try:return explain_pre_explosion(analyze(await svc.klines(symbol.upper(),interval,market,200),symbol.upper(),market,interval))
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
@router.get('/scan-universe')
async def scan_universe(market:str=Query('spot',pattern='^(spot|futures)$'),interval:str='15m',limit:int=Query(10,ge=1,le=30)):
 try:
  base=svc.base(market);path='/fapi/v1/ticker/24hr' if market=='futures' else '/api/v3/ticker/24hr'
  tickers=await svc.get(base+path,{})
  liquid=sorted([x for x in tickers if x['symbol'].endswith('USDT') and not any(z in x['symbol'] for z in ['UPUSDT','DOWNUSDT','BULLUSDT','BEARUSDT'])],key=lambda x:float(x['quoteVolume']),reverse=True)[:limit]
  results=[]
  for item in liquid:
   try:
    c=await svc.klines(item['symbol'],interval,market,100);a=analyze(c,item['symbol'],market,interval)
    results.append({'symbol':item['symbol'],'score':a['score'],'classification':a['classification'],'price':a['last_price'],'relative_volume':a['relative_volume'],'change_24h_pct':float(item['priceChangePercent']),'quote_volume_24h':float(item['quoteVolume'])})
   except Exception:continue
  return {'market':market,'interval':interval,'requested':limit,'scanned':len(results),'results':sorted(results,key=lambda x:x['score'],reverse=True),'note':'Top quote-volume USDT markets only; this is not an exhaustive all-token CEX/DEX scan.'}
 except Exception as e:raise fail(e)
@router.get('/market-rotation')
async def market_rotation(market:str=Query('spot',pattern='^(spot|futures)$'),limit:int=Query(20,ge=5,le=50)):
 try:
  base=svc.base(market);path='/fapi/v1/ticker/24hr' if market=='futures' else '/api/v3/ticker/24hr';all_t=await svc.get(base+path,{})
  pairs=[{'symbol':x['symbol'],'change_24h_pct':float(x['priceChangePercent']),'quote_volume_24h':float(x['quoteVolume']),'last_price':float(x['lastPrice'])} for x in all_t if x['symbol'].endswith('USDT')]
  ranked=sorted(pairs,key=lambda x:x['quote_volume_24h'],reverse=True)[:limit];adv=sum(x['change_24h_pct']>0 for x in ranked)
  return {'market':market,'sample_size':len(ranked),'advancing':adv,'declining':sum(x['change_24h_pct']<0 for x in ranked),'advance_ratio_pct':round(adv/len(ranked)*100,1) if ranked else None,'leaders':sorted(ranked,key=lambda x:x['change_24h_pct'],reverse=True)[:5],'laggards':sorted(ranked,key=lambda x:x['change_24h_pct'])[:5],'note':'Breadth proxy from top quote-volume USDT pairs, not a complete sector-rotation or capital-flow model.'}
 except Exception as e:raise fail(e)
@router.get('/smart-money')
async def smart_money_view(symbol:str='BTCUSDT',market:str=Query('spot',pattern='^(spot|futures)$'),interval:str='1h'):
 try:return smart_money(await svc.klines(symbol.upper(),interval,market,200))
 except Exception as e:raise fail(e)
