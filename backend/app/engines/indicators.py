from math import sqrt
def ema(v,p):
 if len(v)<p:return []
 a=2/(p+1); out=[sum(v[:p])/p]
 for x in v[p:]:out.append(a*x+(1-a)*out[-1])
 return out
def rsi(v,p=14):
 if len(v)<=p:return None
 d=[v[i]-v[i-1] for i in range(1,len(v))]; g=[max(x,0) for x in d]; l=[max(-x,0) for x in d]
 ag=sum(g[:p])/p; al=sum(l[:p])/p
 for i in range(p,len(d)):ag=(ag*(p-1)+g[i])/p; al=(al*(p-1)+l[i])/p
 return 100.0 if al==0 else 100-100/(1+ag/al)
def macd(v):
 f,s=ema(v,12),ema(v,26)
 if not s:return {'line':None,'signal':None,'histogram':None}
 line=[x-y for x,y in zip(f[-len(s):],s)]; sig=ema(line,9)
 return {'line':line[-1],'signal':sig[-1] if sig else None,'histogram':line[-1]-sig[-1] if sig else None}
def atr(c,p=14):
 if len(c)<=p:return None
 tr=[max(x['high']-x['low'],abs(x['high']-c[i-1]['close']),abs(x['low']-c[i-1]['close'])) for i,x in enumerate(c[1:],1)]
 return sum(tr[-p:])/p
def bollinger(v,p=20):
 if len(v)<p:return {'width_pct':None}
 z=v[-p:]; m=sum(z)/p; sd=sqrt(sum((x-m)**2 for x in z)/p)
 return {'upper':m+2*sd,'middle':m,'lower':m-2*sd,'width_pct':4*sd/m*100 if m else None}
