import httpx,os
class MarketData:
 def base(self,m): return os.getenv('BINANCE_FUTURES_BASE_URL','https://fapi.binance.com') if m=='futures' else os.getenv('BINANCE_SPOT_BASE_URL','https://api.binance.com')
 async def get(self,path,params):
  async with httpx.AsyncClient(timeout=15,headers={'User-Agent':'QuantIntelligenceX/1.0'}) as c:
   r=await c.get(path,params=params); r.raise_for_status(); return r.json()
 async def ticker(self,s,m):
  p='/fapi/v1/ticker/24hr' if m=='futures' else '/api/v3/ticker/24hr'; d=await self.get(self.base(m)+p,{'symbol':s})
  return {'provider':'binance_public','market':m,'symbol':s,'price':float(d['lastPrice']),'change_percent':float(d['priceChangePercent']),'quote_volume':float(d['quoteVolume']),'high_24h':float(d['highPrice']),'low_24h':float(d['lowPrice'])}
 async def klines(self,s,i,m,n):
  p='/fapi/v1/klines' if m=='futures' else '/api/v3/klines'; rows=await self.get(self.base(m)+p,{'symbol':s,'interval':i,'limit':n})
  return [{'open_time':x[0],'open':float(x[1]),'high':float(x[2]),'low':float(x[3]),'close':float(x[4]),'volume':float(x[5]),'close_time':x[6],'quote_volume':float(x[7]),'trades':x[8],'taker_buy_base':float(x[9]),'taker_buy_quote':float(x[10])} for x in rows]
 async def depth(self,s,m,limit=100):
  p='/fapi/v1/depth' if m=='futures' else '/api/v3/depth'
  return await self.get(self.base(m)+p,{'symbol':s,'limit':limit})
 async def trades(self,s,m,limit=500):
  p='/fapi/v1/aggTrades' if m=='futures' else '/api/v3/aggTrades'
  rows=await self.get(self.base(m)+p,{'symbol':s,'limit':limit})
  return [{'price':float(x['p']),'qty':float(x['q']),'quote':float(x['p'])*float(x['q']),'buyer_is_maker':bool(x['m']),'time':x['T']} for x in rows]
 async def derivatives(self,s):
  base=self.base('futures');oi=await self.get(base+'/fapi/v1/openInterest',{'symbol':s});funding=await self.get(base+'/fapi/v1/premiumIndex',{'symbol':s});extra={}
  for key,path in [('open_interest_history','/futures/data/openInterestHist'),('global_long_short','/futures/data/globalLongShortAccountRatio'),('taker_ratio','/futures/data/takerlongshortRatio')]:
   try:extra[key]=await self.get(base+path,{'symbol':s,'period':'1h','limit':30})
   except Exception:extra[key]=None
  return {'open_interest':oi,'funding':funding,**extra}
 async def exchange_symbols(self,m):
  p='/fapi/v1/exchangeInfo' if m=='futures' else '/api/v3/exchangeInfo'
  d=await self.get(self.base(m)+p,{})
  return [{'symbol':x['symbol'],'base_asset':x['baseAsset'],'quote_asset':x['quoteAsset'],'status':x['status']} for x in d.get('symbols',[]) if x.get('status')=='TRADING' and x.get('quoteAsset')=='USDT']
