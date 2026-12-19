from statistics import mean
from app.engines.indicators import ema,rsi,macd,atr,bollinger
def analyze(c,symbol,market,interval):
 if len(c)<40:raise ValueError('At least 40 candles are required')
 close=[x['close'] for x in c]; vol=[x['quote_volume'] for x in c]; rv=vol[-1]/mean(vol[-21:-1]) if mean(vol[-21:-1]) else 0
 ef,es=ema(close,9),ema(close,21); m=macd(close); b=bollinger(close); rv_pts=min(30,max(0,(rv-1)*15)); trend=20 if ef[-1]>es[-1] else 0; mp=15 if m['histogram'] is not None and m['histogram']>0 else 0; comp=15 if b['width_pct'] is not None and b['width_pct']<4 else 0; rvsi=rsi(close); rp=10 if rvsi is not None and 50<=rvsi<=68 else 0; br=10 if close[-1]>max(x['high'] for x in c[-21:-1]) else 0
 score=round(min(100,rv_pts+trend+mp+comp+rp+br),1)
 return {'symbol':symbol,'market':market,'interval':interval,'score':score,'classification':'GOLD' if score>=75 else 'GREEN' if score>=55 else 'SILVER','last_price':close[-1],'relative_volume':round(rv,2),'rsi_14':round(rvsi,2) if rvsi is not None else None,'macd':m,'atr_14':atr(c),'bollinger':b,'evidence':{'relative_volume':round(rv_pts,1),'ema_trend':trend,'macd':mp,'compression':comp,'rsi_zone':rp,'breakout':br},'disclaimer':'Heuristic research score; not a prediction or investment advice.'}
