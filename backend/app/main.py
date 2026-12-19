from __future__ import annotations
import asyncio, math, os, time
from datetime import datetime, timezone
from typing import Any
import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

APP_VERSION = "2.0.0"
BINANCE_SPOT = ["https://api.binance.com", "https://api1.binance.com", "https://api-gcp.binance.com"]
BINANCE_FUT = ["https://fapi.binance.com"]
BYBIT = "https://api.bybit.com"
app = FastAPI(title="QUANT INTELLIGENCE X API", version=APP_VERSION, description="Public market data analytics. Simulation only.")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=False, allow_methods=["*"], allow_headers=["*"])

def num(v: Any, default=0.0) -> float:
    try: return float(v)
    except (TypeError, ValueError): return default

def interval_bybit(i: str) -> str:
    return {"1m":"1","3m":"3","5m":"5","15m":"15","30m":"30","1h":"60","2h":"120","4h":"240","6h":"360","12h":"720","1d":"D","1w":"W","1M":"M"}.get(i, "15")

async def get_json(client: httpx.AsyncClient, url: str, params=None):
    r = await client.get(url, params=params, timeout=12)
    r.raise_for_status()
    return r.json()

async def candles(symbol: str, market: str, interval: str, limit: int=300):
    symbol = symbol.upper().strip()
    if not symbol.isalnum() or len(symbol) < 5: raise HTTPException(400, "Invalid symbol")
    if interval not in {"1m","3m","5m","15m","30m","1h","2h","4h","6h","12h","1d","1w","1M"}: raise HTTPException(400, "Unsupported interval")
    limit=max(50,min(int(limit),1000))
    errors=[]
    async with httpx.AsyncClient(headers={"User-Agent":"QuantIntelligenceX/2.0"}) as c:
        roots = BINANCE_FUT if market == "futures" else BINANCE_SPOT
        path = "/fapi/v1/klines" if market == "futures" else "/api/v3/klines"
        for root in roots:
            try:
                raw=await get_json(c,root+path,{"symbol":symbol,"interval":interval,"limit":limit})
                if raw and isinstance(raw,list):
                    return ([{"time":int(x[0]),"open":num(x[1]),"high":num(x[2]),"low":num(x[3]),"close":num(x[4]),"volume":num(x[5]),"quote_volume":num(x[7]),"trades":int(x[8]),"taker_buy_base":num(x[9]),"taker_buy_quote":num(x[10])} for x in raw], "binance")
            except Exception as e: errors.append("Binance: "+str(e)[:180])
        try:
            category="linear" if market=="futures" else "spot"
            raw=await get_json(c,BYBIT+"/v5/market/kline",{"category":category,"symbol":symbol,"interval":interval_bybit(interval),"limit":limit})
            rows=raw.get("result",{}).get("list",[])
            if raw.get("retCode")==0 and rows:
                rows=list(reversed(rows))
                return ([{"time":int(x[0]),"open":num(x[1]),"high":num(x[2]),"low":num(x[3]),"close":num(x[4]),"volume":num(x[5]),"quote_volume":num(x[6]),"trades":0,"taker_buy_base":0.0,"taker_buy_quote":0.0} for x in rows], "bybit")
            errors.append("Bybit: "+str(raw.get("retMsg","empty response")))
        except Exception as e: errors.append("Bybit: "+str(e)[:180])
    raise HTTPException(502, "Market data unavailable from primary Binance and secondary Bybit. "+" | ".join(errors))

def ema(values, period):
    if not values: return []
    k=2/(period+1); out=[values[0]]
    for v in values[1:]: out.append(v*k+out[-1]*(1-k))
    return out

def sma(values, period):
    return [sum(values[max(0,i-period+1):i+1])/len(values[max(0,i-period+1):i+1]) for i in range(len(values))]

def rsi(values, period=14):
    if len(values)<period+1: return None
    gains=[]; losses=[]
    for a,b in zip(values[-period-1:-1],values[-period:]):
        d=b-a; gains.append(max(d,0)); losses.append(max(-d,0))
    ag=sum(gains)/period; al=sum(losses)/period
    return 100 if al==0 else round(100-100/(1+ag/al),2)


async def orderbook_snapshot(symbol: str, market: str):
    async with httpx.AsyncClient() as c:
        errors=[]
        root=BINANCE_FUT[0] if market=="futures" else BINANCE_SPOT[0]
        path="/fapi/v1/depth" if market=="futures" else "/api/v3/depth"
        try:
            d=await get_json(c,root+path,{"symbol":symbol,"limit":100})
            bids=[(num(x[0]),num(x[1])) for x in d.get("bids",[])]
            asks=[(num(x[0]),num(x[1])) for x in d.get("asks",[])]
            provider="binance"
        except Exception as e:
            errors.append("Binance: "+str(e)[:120])
            try:
                d=await get_json(c,BYBIT+"/v5/market/orderbook",{"category":"linear" if market=="futures" else "spot","symbol":symbol,"limit":200})
                result=d.get("result",{})
                bids=[(num(x[0]),num(x[1])) for x in result.get("b",[])]
                asks=[(num(x[0]),num(x[1])) for x in result.get("a",[])]
                provider="bybit"
            except Exception as e:
                raise HTTPException(502,"Order book unavailable from Binance and Bybit: "+str(e)[:180])
    bid_value=sum(p*q for p,q in bids); ask_value=sum(p*q for p,q in asks)
    total=bid_value+ask_value
    best_bid=bids[0][0] if bids else 0; best_ask=asks[0][0] if asks else 0
    return {"provider":provider,"best_bid":best_bid,"best_ask":best_ask,"spread":best_ask-best_bid,"spread_percent":round((best_ask-best_bid)/((best_ask+best_bid)/2)*100,5) if best_bid and best_ask else None,"bid_notional":round(bid_value,2),"ask_notional":round(ask_value,2),"imbalance_percent":round((bid_value-ask_value)/total*100,2) if total else None,"top_bid_levels":[{"price":p,"quantity":q} for p,q in bids[:10]],"top_ask_levels":[{"price":p,"quantity":q} for p,q in asks[:10]]}

async def recent_trade_flow(symbol: str, market: str):
    async with httpx.AsyncClient() as c:
        root=BINANCE_FUT[0] if market=="futures" else BINANCE_SPOT[0]
        path="/fapi/v1/aggTrades" if market=="futures" else "/api/v3/aggTrades"
        try:
            raw=await get_json(c,root+path,{"symbol":symbol,"limit":500})
            buy=sum(num(x["q"]) for x in raw if not x.get("m",False))
            sell=sum(num(x["q"]) for x in raw if x.get("m",False))
            return {"provider":"binance","buy_volume":buy,"sell_volume":sell,"delta":buy-sell,"buy_share_percent":round(buy/(buy+sell)*100,2) if buy+sell else None,"trades_count":len(raw),"method":"Aggregate trades; buyer-maker flag identifies taker side"}
        except Exception:
            raw=await get_json(c,BYBIT+"/v5/market/recent-trade",{"category":"linear" if market=="futures" else "spot","symbol":symbol,"limit":500})
            items=raw.get("result",{}).get("list",[])
            buy=sum(num(x.get("size")) for x in items if x.get("side")=="Buy")
            sell=sum(num(x.get("size")) for x in items if x.get("side")=="Sell")
            return {"provider":"bybit","buy_volume":buy,"sell_volume":sell,"delta":buy-sell,"buy_share_percent":round(buy/(buy+sell)*100,2) if buy+sell else None,"trades_count":len(items),"method":"Bybit recent public trades"}

def analyze(rows):
    if len(rows)<30: raise HTTPException(422,"At least 30 candles are required for analysis")
    close=[x["close"] for x in rows]; high=[x["high"] for x in rows]; low=[x["low"] for x in rows]; vol=[x["volume"] for x in rows]
    e9=ema(close,9); e21=ema(close,21); e50=ema(close,50); e200=ema(close,200)
    tr=[]
    for i,x in enumerate(rows):
        prev=close[i-1] if i else x["close"]
        tr.append(max(x["high"]-x["low"],abs(x["high"]-prev),abs(x["low"]-prev)))
    atr=sum(tr[-14:])/14; avgvol=sum(vol[-21:-1])/max(1,len(vol[-21:-1])); rv=vol[-1]/avgvol if avgvol else 0
    macd_line=[a-b for a,b in zip(ema(close,12),ema(close,26))]; sig=ema(macd_line,9)
    typical=[(x["high"]+x["low"]+x["close"])/3 for x in rows[-50:]]
    vwap=sum(p*x["volume"] for p,x in zip(typical,rows[-50:]))/max(sum(x["volume"] for x in rows[-50:]),1e-12)
    mean=sum(close[-20:])/20; sd=(sum((x-mean)**2 for x in close[-20:])/20)**.5
    upper=mean+2*sd; lower=mean-2*sd
    obv=[0]
    for i in range(1,len(close)): obv.append(obv[-1]+(vol[i] if close[i]>close[i-1] else -vol[i] if close[i]<close[i-1] else 0))
    delta=sum(x["taker_buy_base"]-(x["volume"]-x["taker_buy_base"]) for x in rows[-20:] if x["taker_buy_base"]>0)
    recent_hi=max(high[-20:-1]); recent_lo=min(low[-20:-1]); last=close[-1]
    body=abs(rows[-1]["close"]-rows[-1]["open"]); candle_range=max(rows[-1]["high"]-rows[-1]["low"],1e-12)
    compression=(upper-lower)/max(mean,1e-12)*100
    trend="BULLISH" if e9[-1]>e21[-1]>e50[-1] else "BEARISH" if e9[-1]<e21[-1]<e50[-1] else "NEUTRAL"
    r=rsi(close)
    macd_hist=macd_line[-1]-sig[-1]
    sma20=sum(close[-20:])/20; sma50=sum(close[-50:])/50
    stoch_low=min(low[-14:]); stoch_high=max(high[-14:])
    stochastic=(close[-1]-stoch_low)/(stoch_high-stoch_low)*100 if stoch_high>stoch_low else 50
    plus_dm=[]; minus_dm=[]
    for i in range(1,len(rows)):
        up=high[i]-high[i-1]; down=low[i-1]-low[i]
        plus_dm.append(up if up>down and up>0 else 0)
        minus_dm.append(down if down>up and down>0 else 0)
    tr14=sum(tr[-14:]); plus_di=100*sum(plus_dm[-14:])/max(tr14,1e-12); minus_di=100*sum(minus_dm[-14:])/max(tr14,1e-12)
    adx=100*abs(plus_di-minus_di)/max(plus_di+minus_di,1e-12)
    fib_hi=max(high[-100:]); fib_lo=min(low[-100:]); fib_range=fib_hi-fib_lo
    fibonacci={"0.0":fib_hi,"0.236":fib_hi-fib_range*.236,"0.382":fib_hi-fib_range*.382,"0.5":fib_hi-fib_range*.5,"0.618":fib_hi-fib_range*.618,"0.786":fib_hi-fib_range*.786,"1.0":fib_lo}
    vol_mean=sum(vol[-21:-1])/max(1,len(vol[-21:-1])); vol_sd=(sum((v-vol_mean)**2 for v in vol[-21:-1])/max(1,len(vol[-21:-1])))**.5
    volume_z=(vol[-1]-vol_mean)/vol_sd if vol_sd else 0
    supertrend_mid=(high[-1]+low[-1])/2
    # Weighted evidence score is a heuristic, not a calibrated probability.
    components={"trend":20 if trend=="BULLISH" else 0 if trend=="BEARISH" else 10,"rsi":15 if r is not None and 48<=r<=68 else 8 if r is not None and r<75 else 0,"volume":15 if rv>=1.8 else 8 if rv>=1.2 else 0,"macd":15 if macd_hist>0 else 0,"breakout":15 if last>recent_hi else 0,"compression":10 if compression<4 else 0,"vwap":10 if last>vwap else 0}
    score=round(sum(components.values()))
    return {"last_price":last,"rsi_14":r,"ema_9":round(e9[-1],8),"ema_21":round(e21[-1],8),"ema_50":round(e50[-1],8),"sma_20":round(sma20,8),"sma_50":round(sma50,8),"stochastic_14":round(stochastic,2),"adx_14":round(adx,2),"plus_di_14":round(plus_di,2),"minus_di_14":round(minus_di,2),"fibonacci_100_candles":fibonacci,"volume_z_score":round(volume_z,3),"supertrend_upper_approx":round(supertrend_mid+3*atr,8),"supertrend_lower_approx":round(supertrend_mid-3*atr,8),"ema_200":round(e200[-1],8),"macd":{"line":round(macd_line[-1],8),"signal":round(sig[-1],8),"histogram":round(macd_hist,8)},"atr_14":round(atr,8),"atr_percent":round(atr/max(last,1e-12)*100,4),"vwap":round(vwap,8),"bollinger":{"middle":mean,"upper":upper,"lower":lower,"width_percent":round(compression,4)},"relative_volume":round(rv,3),"obv":round(obv[-1],4),"taker_delta_base":round(delta,6) if delta else None,"trend":trend,"score":score,"score_type":"heuristic_evidence_score_not_probability","score_components":components,"recent_resistance":recent_hi,"recent_support":recent_lo,"breakout_up":last>recent_hi,"breakout_down":last<recent_lo,"candle_body_ratio":round(body/candle_range,3),"candle_time":rows[-1]["time"]}

def structure(rows):
    hi=[x["high"] for x in rows]; lo=[x["low"] for x in rows]; cl=[x["close"] for x in rows]
    pivh=[]; pivl=[]
    for i in range(2,len(rows)-2):
        if hi[i]>=max(hi[i-2:i+3]): pivh.append({"index":i,"price":hi[i]})
        if lo[i]<=min(lo[i-2:i+3]): pivl.append({"index":i,"price":lo[i]})
    last=cl[-1]; rh=max(hi[-30:-1]); rl=min(lo[-30:-1])
    gaps=[]
    for i in range(2,len(rows)):
        if lo[i]>hi[i-2]: gaps.append({"type":"BULLISH_FVG","low":hi[i-2],"high":lo[i],"candle_index":i})
        if hi[i]<lo[i-2]: gaps.append({"type":"BEARISH_FVG","low":hi[i],"high":lo[i-2],"candle_index":i})
    blocks=[]
    for i in range(max(1,len(rows)-25),len(rows)-1):
        nxt=rows[i+1]
        if rows[i]["close"]<rows[i]["open"] and nxt["close"]>rows[i]["high"]: blocks.append({"type":"BULLISH_ORDER_BLOCK","low":rows[i]["low"],"high":rows[i]["high"],"candle_index":i})
        if rows[i]["close"]>rows[i]["open"] and nxt["close"]<rows[i]["low"]: blocks.append({"type":"BEARISH_ORDER_BLOCK","low":rows[i]["low"],"high":rows[i]["high"],"candle_index":i})
    equal_hi=[p for p in pivh[-10:] if abs(p["price"]-last)/max(last,1e-12)<0.003]
    equal_lo=[p for p in pivl[-10:] if abs(p["price"]-last)/max(last,1e-12)<0.003]
    return {"structure":"BULLISH_BOS" if last>rh else "BEARISH_BOS" if last<rl else "RANGE_OR_UNCONFIRMED","recent_swing_highs":pivh[-8:],"recent_swing_lows":pivl[-8:],"recent_fair_value_gaps":gaps[-15:],"order_blocks":blocks[-10:],"equal_high_candidates":equal_hi,"equal_low_candidates":equal_lo,"resistance":rh,"support":rl,"method":"OHLCV rule-based approximation; not institutional order-flow data"}

async def ticker(symbol, market):
    async with httpx.AsyncClient() as c:
        errors=[]
        roots=BINANCE_FUT if market=="futures" else BINANCE_SPOT
        path="/fapi/v1/ticker/price" if market=="futures" else "/api/v3/ticker/price"
        for root in roots:
            try:
                d=await get_json(c,root+path,{"symbol":symbol})
                return {"symbol":symbol,"price":num(d["price"]),"provider":"binance","market":market}
            except Exception as e: errors.append(str(e)[:120])
        try:
            d=await get_json(c,BYBIT+"/v5/market/tickers",{"category":"linear" if market=="futures" else "spot","symbol":symbol})
            item=d["result"]["list"][0]
            if d.get("retCode")==0:return {"symbol":symbol,"price":num(item["lastPrice"]),"provider":"bybit","market":market}
        except Exception as e: errors.append(str(e)[:120])
    raise HTTPException(502,"Ticker unavailable from Binance and Bybit: "+"; ".join(errors))

@app.get("/")
async def root(): return {"service":"QUANT INTELLIGENCE X API","version":APP_VERSION,"docs":"/docs","health":"/api/v1/health"}
@app.get("/api/v1/health")
async def health():
    return {"status":"ok","version":APP_VERSION,"timestamp":datetime.now(timezone.utc).isoformat(),"providers":{"primary":"Binance public market data","secondary":"Bybit V5 public market data"},"trading_mode":"PAPER_ONLY"}
@app.get("/api/v1/markets/klines")
async def market_klines(symbol:str="BTCUSDT",market:str="spot",interval:str="15m",limit:int=120):
    if engine=="multi-timeframe": return await multi_timeframe(symbol,market)
    if engine in {"market-rotation","scan-universe"}: return await universe_scan(market,limit)
    if market not in {"spot","futures"}: raise HTTPException(400,"market must be spot or futures")
    rows,provider=await candles(symbol,market,interval,limit)
    return rows
@app.get("/api/v1/markets/ticker")
async def market_ticker(symbol:str="BTCUSDT",market:str="spot"):
    if market not in {"spot","futures"}: raise HTTPException(400,"market must be spot or futures")
    return await ticker(symbol,market)

@app.get("/api/v1/intelligence/{engine}")
async def intelligence(engine:str,symbol:str="BTCUSDT",market:str="spot",interval:str="15m",limit:int=300,entry:float|None=None,stop:float|None=None,risk_usd:float=25):
    if engine=="risk-plan":
        if entry is None or stop is None or entry<=0 or stop<=0 or entry==stop or risk_usd<=0: raise HTTPException(400,"Provide positive entry, stop and risk_usd; entry and stop must differ")
        distance=abs(entry-stop); qty=risk_usd/distance
        return {"entry":entry,"stop":stop,"risk_budget_usd":risk_usd,"risk_per_unit":distance,"position_quantity":qty,"notional_usd":qty*entry,"risk_percent_of_notional":round(risk_usd/(qty*entry)*100,4),"mode":"PAPER_ONLY"}
    if market not in {"spot","futures"}: raise HTTPException(400,"market must be spot or futures")
    rows,provider=await candles(symbol,market,interval,limit)
    a=analyze(rows); s=structure(rows)
    base={"symbol":symbol.upper(),"market":market,"interval":interval,"provider":provider,"as_of":datetime.now(timezone.utc).isoformat(),"candles_used":len(rows)}
    if engine=="technical": return {**base,**a}
    if engine in {"structure","smart-money"}: return {**base,**s}
    if engine=="orderbook": return {**base,**(await orderbook_snapshot(symbol,market))}
    if engine=="order-flow":
        flow=await recent_trade_flow(symbol,market)
        return {**base,**flow,"candle_taker_buy_base":sum(x["taker_buy_base"] for x in rows[-50:]) or None,"candle_volume":sum(x["volume"] for x in rows[-50:])}
    if engine=="liquidity":
        book=await orderbook_snapshot(symbol,market)
        bins={}
        lo=min(x["low"] for x in rows[-100:]); hi=max(x["high"] for x in rows[-100:]); step=(hi-lo)/20 if hi>lo else 1
        for x in rows[-100:]:
            k=round((x["close"]-lo)/step) if step else 0; bins[k]=bins.get(k,0)+x["volume"]
        ranked=sorted([{"price_level":round(lo+k*step,8),"volume":round(v,4)} for k,v in bins.items()],key=lambda z:z["volume"],reverse=True)[:8]
        return {**base,**book,"high_volume_price_nodes":ranked,"range_high":max(x["high"] for x in rows[-100:]),"range_low":min(x["low"] for x in rows[-100:]),"method":"Live top-of-book snapshot plus close-price historical volume buckets"}
    if engine=="pre-explosion":
        score=a["score"]; return {**base,**a,"classification":"HIGH_EARLY_SETUP" if score>=75 else "WATCH" if score>=55 else "LOW_EVIDENCE","signals":{"trend":a["trend"],"volume_expansion":a["relative_volume"]>=1.8,"volatility_compression":a["bollinger"]["width_percent"]<4,"breakout_up":a["breakout_up"],"momentum_positive":a["macd"]["histogram"]>0},"caveat":"Heuristic setup score, not a probability or guarantee of future price explosion"}
    if engine=="volume-anomaly": return {**base,"relative_volume":a["relative_volume"],"volume_z_score":a["volume_z_score"],"anomaly":a["volume_z_score"]>=2.5 or a["relative_volume"]>=2.0}
    if engine=="volatility-compression": return {**base,"bollinger_width_percent":a["bollinger"]["width_percent"],"atr_percent":a["atr_percent"],"compressed":a["bollinger"]["width_percent"]<4}
    if engine=="breakout": return {**base,"resistance":a["recent_resistance"],"support":a["recent_support"],"breakout_up":a["breakout_up"],"breakout_down":a["breakout_down"],"relative_volume":a["relative_volume"],"confirmed_up":a["breakout_up"] and a["relative_volume"]>1.2}
    if engine=="fibonacci": return {**base,"levels":a["fibonacci_100_candles"],"current_price":a["last_price"]}
    if engine=="momentum": return {**base,"rsi_14":a["rsi_14"],"macd":a["macd"],"stochastic_14":a["stochastic_14"],"adx_14":a["adx_14"],"trend":a["trend"]}
    if engine=="regime":
        regime="TRENDING" if a["trend"]!="NEUTRAL" and a["atr_percent"]>0.5 else "RANGE" if a["bollinger"]["width_percent"]<5 else "HIGH_VOLATILITY"
        return {**base,"regime":regime,"trend":a["trend"],"atr_percent":a["atr_percent"],"bollinger_width_percent":a["bollinger"]["width_percent"]}
    if engine=="backtest":
        fast=ema([x["close"] for x in rows],9); slow=ema([x["close"] for x in rows],21); trades=[]; pos=None
        for i in range(22,len(rows)):
            if pos is None and fast[i]>slow[i] and fast[i-1]<=slow[i-1]: pos=(i,rows[i]["close"])
            elif pos and fast[i]<slow[i] and fast[i-1]>=slow[i-1]:
                trades.append((rows[i]["close"]-pos[1])/pos[1]*100);pos=None
        return {**base,"strategy":"EMA 9/21 crossover, long-only, close-to-close, no fees/slippage","closed_trades":len(trades),"win_rate_percent":round(sum(x>0 for x in trades)/len(trades)*100,2) if trades else None,"total_return_percent":round(sum(trades),3),"average_trade_percent":round(sum(trades)/len(trades),3) if trades else None,"trade_returns_percent":[round(x,3) for x in trades]}
    if engine=="explain":
        return {**base,"score":a["score"],"classification":"Bullish evidence" if a["trend"]=="BULLISH" and a["score"]>=55 else "Bearish evidence" if a["trend"]=="BEARISH" else "Mixed / insufficient evidence","evidence":a["score_components"],"explanation":"Deterministic explanation from measured OHLCV features. This endpoint does not call a generative AI model."}
    if engine=="whales":
        large=sorted([{"time":x["time"],"price":x["close"],"base_volume":x["volume"],"quote_volume":x["quote_volume"]} for x in rows if x["quote_volume"]>0],key=lambda z:z["quote_volume"],reverse=True)[:10]
        return {**base,"largest_candles_by_quote_volume":large,"method":"Large candle-volume proxy, not identified whale wallets or individual trade prints"}
    if engine=="derivatives":
        if market!="futures": raise HTTPException(400,"Select Futures market to query derivatives metrics")
        async with httpx.AsyncClient() as c:
            oi=None; funding=None; ratio=None; source="binance"
            try:
                oi=await get_json(c,"https://fapi.binance.com/fapi/v1/openInterest",{"symbol":symbol})
                funding=await get_json(c,"https://fapi.binance.com/fapi/v1/premiumIndex",{"symbol":symbol})
                ratio=await get_json(c,"https://fapi.binance.com/futures/data/globalLongShortAccountRatio",{"symbol":symbol,"period":"15m","limit":1})
            except Exception:
                source="bybit_fallback"
                try:
                    d=await get_json(c,BYBIT+"/v5/market/tickers",{"category":"linear","symbol":symbol}); funding={"lastFundingRate":d["result"]["list"][0].get("fundingRate"),"markPrice":d["result"]["list"][0].get("markPrice")}
                except Exception: pass
            return {**base,"derivatives_provider":source,"open_interest":num(oi.get("openInterest")) if oi else None,"funding_rate":num(funding.get("lastFundingRate")) if funding else None,"mark_price":num(funding.get("markPrice")) if funding else None,"global_long_short_ratio":num(ratio[0].get("longShortRatio")) if ratio else None,"data_gaps":"Unavailable fields are null, never fabricated"}
    raise HTTPException(404,"Unknown engine. Available: technical, order-flow, orderbook, liquidity, pre-explosion, structure, smart-money, volume-anomaly, volatility-compression, breakout, fibonacci, momentum, regime, backtest, explain, whales, derivatives")

@app.get("/api/v1/intelligence/multi-timeframe")
async def multi_timeframe(symbol:str="BTCUSDT",market:str="spot"):
    out={}
    for tf in ["5m","15m","1h","4h","1d"]:
        rows,p=await candles(symbol,market,tf,160); a=analyze(rows)
        out[tf]={"trend":a["trend"],"score":a["score"],"rsi_14":a["rsi_14"],"provider":p}
    return {"symbol":symbol,"market":market,"timeframes":out,"consensus":"BULLISH" if sum(x["trend"]=="BULLISH" for x in out.values())>=4 else "BEARISH" if sum(x["trend"]=="BEARISH" for x in out.values())>=4 else "MIXED"}

@app.get("/api/v1/intelligence/risk-plan")
async def risk_plan(entry:float=Query(...,gt=0),stop:float=Query(...,gt=0),risk_usd:float=Query(25,gt=0)):
    distance=abs(entry-stop)
    if distance<=0: raise HTTPException(400,"Entry and stop must differ")
    qty=risk_usd/distance
    return {"entry":entry,"stop":stop,"risk_budget_usd":risk_usd,"risk_per_unit":distance,"position_quantity":qty,"notional_usd":qty*entry,"risk_percent_of_notional":round(risk_usd/(qty*entry)*100,4),"mode":"PAPER_ONLY"}

async def universe_scan(market: str, limit: int):
    if market not in {"spot","futures"}: raise HTTPException(400,"market must be spot or futures")
    limit=max(1,min(limit,40))
    async with httpx.AsyncClient() as c:
        try:
            if market=="futures":
                info=await get_json(c,"https://fapi.binance.com/fapi/v1/exchangeInfo")
                tickers=await get_json(c,"https://fapi.binance.com/fapi/v1/ticker/24hr")
                allowed={x["symbol"] for x in info.get("symbols",[]) if x.get("status")=="TRADING" and x.get("quoteAsset")=="USDT" and x.get("contractType")=="PERPETUAL"}
            else:
                info=await get_json(c,BINANCE_SPOT[0]+"/api/v3/exchangeInfo")
                tickers=await get_json(c,BINANCE_SPOT[0]+"/api/v3/ticker/24hr")
                allowed={x["symbol"] for x in info.get("symbols",[]) if x.get("status")=="TRADING" and x.get("quoteAsset")=="USDT" and x.get("isSpotTradingAllowed",True)}
            rows=[x for x in tickers if x.get("symbol") in allowed]
            rows.sort(key=lambda x:num(x.get("quoteVolume")),reverse=True)
            selected=rows[:limit]; provider="binance"
        except Exception as e:
            try:
                raw=await get_json(c,BYBIT+"/v5/market/tickers",{"category":"linear" if market=="futures" else "spot"})
                selected=sorted([x for x in raw.get("result",{}).get("list",[]) if x.get("symbol","").endswith("USDT")],key=lambda x:num(x.get("turnover24h")),reverse=True)[:limit]
                provider="bybit"
            except Exception as second:
                raise HTTPException(502,"Exchange universe unavailable from Binance and Bybit: "+str(second)[:160])
    sem=asyncio.Semaphore(5)
    async def inspect(item):
        symbol=item["symbol"]
        async with sem:
            try:
                candles_data,p=await candles(symbol,market,"15m",180)
                a=analyze(candles_data)
                return {"symbol":symbol,"last_price":a["last_price"],"change_24h_percent":num(item.get("priceChangePercent")) if provider=="binance" else None,"quote_volume_24h":num(item.get("quoteVolume") or item.get("turnover24h")),"relative_volume":a["relative_volume"],"trend":a["trend"],"score":a["score"],"provider":p}
            except Exception as e:
                return {"symbol":symbol,"quote_volume_24h":num(item.get("quoteVolume") or item.get("turnover24h")),"analysis_status":"unavailable","error":str(e)[:100]}
    results=await asyncio.gather(*(inspect(x) for x in selected))
    return {"market":market,"universe_size":len(allowed) if provider=="binance" else len(selected),"scanned":len(results),"provider":provider,"results":sorted(results,key=lambda x:x.get("score",-1),reverse=True),"as_of":datetime.now(timezone.utc).isoformat()}

@app.get("/api/v1/intelligence/market-rotation")
async def market_rotation(market:str="spot",limit:int=20):
    return await universe_scan(market,limit)

@app.get("/api/v1/intelligence/scan-universe")
async def scan_universe(market:str="spot",interval:str="15m",limit:int=15):
    return await universe_scan(market,limit)

@app.get("/api/v1/intelligence/engines")
async def engines_registry():
    active=[
      ("technical","Technical indicator suite","EMA, SMA, RSI, MACD, ATR, VWAP, Bollinger, Stochastic, ADX, Fibonacci"),
      ("pre-explosion","Pre-Explosion Radar","Rule-based early setup evidence score"),
      ("order-flow","Trade Flow / CVD proxy","Public aggregate trades and taker-side delta"),
      ("orderbook","Order Book Imbalance","Live public depth snapshot"),
      ("liquidity","Liquidity Intelligence","Order book plus historical volume-by-price buckets"),
      ("structure","Market Structure","Swing pivots, BOS candidates, FVG"),
      ("smart-money","Smart Money","Rule-based OB/FVG/equal-high-low approximation"),
      ("volume-anomaly","Volume Anomaly","Relative volume and z-score"),
      ("volatility-compression","Volatility Compression","Bollinger width and ATR"),
      ("breakout","Breakout Detector","Recent range break with volume confirmation"),
      ("fibonacci","Fibonacci Levels","Rolling 100-candle retracement levels"),
      ("momentum","Momentum Engine","RSI, MACD, Stochastic, ADX"),
      ("regime","Market Regime","Trend/range/volatility classification"),
      ("derivatives","Futures Analytics","Open interest, funding, long/short ratio where available"),
      ("multi-timeframe","Multi-Timeframe","5m, 15m, 1h, 4h, 1d consensus"),
      ("backtest","Backtesting","EMA 9/21 simple long-only historical simulation"),
      ("risk-plan","Risk Calculator","Position size from entry, stop and risk budget"),
      ("whales","Large Volume Prints","Largest candle-volume proxies, not wallet identification"),
      ("market-rotation","Market Rotation","Exchange universe ranking and selected-symbol analysis"),
      ("scan-universe","Global Market Scanner","USDT pairs from exchange metadata and tickers")]
    return {"implemented_count":len(active),"engines":[{"id":x[0],"name":x[1],"capability":x[2],"status":"implemented"} for x in active],"trading_mode":"PAPER_ONLY","important":"Status means code exists; provider availability is checked per request. Heuristic engines are not calibrated predictive probabilities."}

@app.get("/api/v1/intelligence/whales")
async def whales(symbol:str="BTCUSDT",market:str="spot"):
    return await intelligence("whales",symbol,market,"15m",300)


@app.get('/api/v1/hunter/room')
async def hunter_room(market: str = 'spot', interval: str = '5m', limit: int = 30, min_score: int = 55):
    if market not in {'spot','futures'}: raise HTTPException(400,'market must be spot or futures')
    if interval not in {'1m','5m','15m','1h'}: raise HTTPException(400,'unsupported interval')
    limit=max(5,min(limit,60)); min_score=max(0,min(min_score,100))
    async with httpx.AsyncClient() as c:
        try:
            if market=='futures':
                info=await get_json(c,BINANCE_FUT[0]+'/fapi/v1/exchangeInfo'); ticks=await get_json(c,BINANCE_FUT[0]+'/fapi/v1/ticker/24hr')
                allowed={x['symbol'] for x in info.get('symbols',[]) if x.get('status')=='TRADING' and x.get('quoteAsset')=='USDT' and x.get('contractType')=='PERPETUAL'}
            else:
                info=await get_json(c,BINANCE_SPOT[0]+'/api/v3/exchangeInfo'); ticks=await get_json(c,BINANCE_SPOT[0]+'/api/v3/ticker/24hr')
                allowed={x['symbol'] for x in info.get('symbols',[]) if x.get('status')=='TRADING' and x.get('quoteAsset')=='USDT' and x.get('isSpotTradingAllowed',True)}
            universe=[x for x in ticks if x.get('symbol') in allowed]; universe.sort(key=lambda x:num(x.get('quoteVolume')),reverse=True); universe=universe[:limit]; provider='binance'
        except Exception:
            try:
                raw=await get_json(c,BYBIT+'/v5/market/tickers',{'category':'linear' if market=='futures' else 'spot'})
                universe=[x for x in raw.get('result',{}).get('list',[]) if x.get('symbol','').endswith('USDT')]; universe.sort(key=lambda x:num(x.get('turnover24h')),reverse=True); universe=universe[:limit]; provider='bybit'
            except Exception as e: raise HTTPException(502,'Hunter universe unavailable: '+str(e)[:120])
    sem=asyncio.Semaphore(5)
    async def inspect(item):
        async with sem:
            try:
                symbol=item['symbol']; rows,source=await candles(symbol,market,interval,180); a=analyze(rows); closes=[x['close'] for x in rows]; price=a['last_price']; atr=a['atr_14']
                bar_minutes={'1m':1,'5m':5,'15m':15,'1h':60}[interval]; bars15=round(15/bar_minutes); bars60=round(60/bar_minutes); change_last=(closes[-1]/closes[-2]-1)*100 if closes[-2] else 0; change15=(closes[-1]/closes[-1-bars15]-1)*100 if bars15>=1 and len(closes)>bars15 and closes[-1-bars15] else None; change60=(closes[-1]/closes[-1-bars60]-1)*100 if bars60>=1 and len(closes)>bars60 and closes[-1-bars60] else None
                width=a['bollinger']['width_percent']; stretch=abs(price-a['ema_9'])/max(atr,1e-12)
                score=(25 if width<3 else 18 if width<4.5 else 8 if width<7 else 0)+(20 if a['relative_volume']>=1.7 else 14 if a['relative_volume']>=1.3 else 6 if a['relative_volume']>=1 else 0)+(15 if a['trend']=='BULLISH' else 7 if a['trend']=='NEUTRAL' else 0)+(15 if a['macd']['histogram']>0 and (a['rsi_14'] or 0)>=48 else 7 if a['macd']['histogram']>0 else 0)+(10 if a['taker_delta_base'] and a['taker_delta_base']>0 else 0)+(15 if stretch<.7 else 10 if stretch<1.2 else 4 if stretch<2 else 0)
                last_candle_atr=abs(closes[-1]-closes[-2])/max(atr,1e-12); expansion_penalty=20 if last_candle_atr>=2 else 10 if last_candle_atr>=1.25 else 0; score=max(0,score-expansion_penalty)
                if score<min_score:return None
                direction='LONG' if a['trend']!='BEARISH' and a['macd']['histogram']>0 else 'WATCH'
                return {'symbol':symbol,'score':score,'stage':'EARLY_SETUP' if score>=75 else 'FORMING' if score>=65 else 'WATCHLIST','direction':direction,'price':price,'movement':{'last_candle_percent':round(change_last,3),'15m_percent':round(change15,3) if change15 is not None else None,'60m_percent':round(change60,3) if change60 is not None else None,'relative_volume':a['relative_volume'],'rsi':a['rsi_14'],'compression_percent':width,'trend':a['trend'],'last_candle_atr':round(last_candle_atr,3),'expansion_penalty':expansion_penalty},'plan':{'entry_low':round(price-atr*.25,10),'entry_high':round(price+atr*.15,10),'stop':round(price-atr*1.5,10),'target_1':round(price+atr*1.5,10) if direction=='LONG' else None,'target_2':round(price+atr*2.5,10) if direction=='LONG' else None,'target_3':round(price+atr*4,10) if direction=='LONG' else None},'path':closes[-24:],'as_of':datetime.now(timezone.utc).isoformat(),'provider':source,'interval':interval,'market':market}
            except Exception as e:return {'symbol':item.get('symbol','?'),'analysis_status':'unavailable','error':str(e)[:120]}
    results=await asyncio.gather(*(inspect(x) for x in universe)); failures=[x for x in results if x and x.get('analysis_status')=='unavailable']; found=sorted([x for x in results if x and 'score' in x],key=lambda x:x['score'],reverse=True)
    return {'mode':'OPPORTUNITY_HUNT_ONLY','provider':provider,'market':market,'interval':interval,'universe_checked':len(universe),'analyzed':len(found),'unavailable':len(failures),'opportunities_found':len(found),'analysis_note':'Heuristic evidence score, not a calibrated probability. Validate lead time and false positives with historical replay.','as_of':datetime.now(timezone.utc).isoformat(),'opportunities':found,'data_errors':failures[:5]}
