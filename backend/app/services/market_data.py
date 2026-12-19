import httpx,os
class MarketData:
 def base(self,m): return os.getenv('BINANCE_FUTURES_BASE_URL','https://fapi.binance.com') if m=='futures' else os.getenv('BINANCE_SPOT_BASE_URL','https://api.binance.com')
 async def get(self,path,params):
  async with httpx.AsyncClient(timeout=12) as c:
   r=await c.get(path,params=params); r.raise_for_status(); return r.json()
 async def ticker(self,s,m):
  p='/fapi/v1/ticker/24hr' if m=='futures' else '/api/v3/ticker/24hr'; d=await self.get(self.base(m)+p,{'symbol':s})
  return {'provider':'binance_public','market':m,'symbol':s,'price':float(d['lastPrice']),'change_percent':float(d['priceChangePercent']),'quote_volume':float(d['quoteVolume'])}
 async def klines(self,s,i,m,n):
  p='/fapi/v1/klines' if m=='futures' else '/api/v3/klines'; rows=await self.get(self.base(m)+p,{'symbol':s,'interval':i,'limit':n})
  return [{'open':float(x[1]),'high':float(x[2]),'low':float(x[3]),'close':float(x[4]),'volume':float(x[5]),'quote_volume':float(x[7])} for x in rows]
