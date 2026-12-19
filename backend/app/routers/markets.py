from fastapi import APIRouter,HTTPException,Query
from app.services.market_data import MarketData
router=APIRouter(prefix='/markets',tags=['Market data'])
svc=MarketData()
@router.get('/ticker')
async def ticker(symbol:str='BTCUSDT',market:str=Query('spot',pattern='^(spot|futures)$')):
 try: return await svc.ticker(symbol.upper(),market)
 except Exception as e: raise HTTPException(502,'Public market data unavailable: '+type(e).__name__)
@router.get('/klines')
async def klines(symbol:str='BTCUSDT',interval:str='15m',market:str=Query('spot',pattern='^(spot|futures)$'),limit:int=Query(200,ge=50,le=500)):
 try: return await svc.klines(symbol.upper(),interval,market,limit)
 except Exception as e: raise HTTPException(502,'Public market data unavailable: '+type(e).__name__)
