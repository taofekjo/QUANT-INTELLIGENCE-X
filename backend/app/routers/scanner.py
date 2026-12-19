from fastapi import APIRouter,HTTPException,Query
from app.services.market_data import MarketData
from app.engines.pre_explosion import analyze
router=APIRouter(prefix='/scanner',tags=['Scanner'])
svc=MarketData()
@router.get('/pre-explosion')
async def scan(symbol:str='BTCUSDT',market:str=Query('spot',pattern='^(spot|futures)$'),interval:str='15m'):
 try: return analyze(await svc.klines(symbol.upper(),interval,market,200),symbol.upper(),market,interval)
 except ValueError as e: raise HTTPException(422,str(e))
 except Exception as e: raise HTTPException(502,'Public market data unavailable: '+type(e).__name__)
