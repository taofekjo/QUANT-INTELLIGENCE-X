from statistics import mean, pstdev
from app.engines.indicators import ema,rsi,macd,atr,bollinger
def order_flow(trades):
    if not trades:return {'buy_quote':0,'sell_quote':0,'delta':0,'cvd_proxy':0,'imbalance':0,'trade_count':0}
    buy=sum(t['quote'] for t in trades if not t['buyer_is_maker']); sell=sum(t['quote'] for t in trades if t['buyer_is_maker']); total=buy+sell
    return {'buy_quote':round(buy,2),'sell_quote':round(sell,2),'delta':round(buy-sell,2),'cvd_proxy':round(buy-sell,2),'imbalance':round((buy-sell)/total,4) if total else 0,'trade_count':len(trades)}
def liquidity(book):
    bids=book.get('bids',[]); asks=book.get('asks',[]); bv=sum(float(p)*float(q) for p,q in bids); av=sum(float(p)*float(q) for p,q in asks); total=bv+av
    mid=(float(bids[0][0])+float(asks[0][0]))/2 if bids and asks else None
    return {'bid_quote_depth':round(bv,2),'ask_quote_depth':round(av,2),'imbalance':round((bv-av)/total,4) if total else 0,'spread_pct':round((float(asks[0][0])-float(bids[0][0]))/mid*100,5) if mid else None,'largest_bid_wall':max((round(float(p)*float(q),2) for p,q in bids),default=0),'largest_ask_wall':max((round(float(p)*float(q),2) for p,q in asks),default=0)}
def derivatives(oi,funding,open_interest_history=None,global_long_short=None,taker_ratio=None):
    hist=open_interest_history or [];ls=(global_long_short or [None])[-1];taker=(taker_ratio or [None])[-1]
    change=None
    if len(hist)>1:
        first=float(hist[0].get('sumOpenInterest',0));last=float(hist[-1].get('sumOpenInterest',0));change=round((last/first-1)*100,3) if first else None
    return {'open_interest_contracts':float(oi.get('openInterest',0)),'open_interest_change_30h_pct':change,'funding_rate':float(funding.get('lastFundingRate',0)),'next_funding_time':funding.get('nextFundingTime'),'mark_price':float(funding.get('markPrice',0)),'index_price':float(funding.get('indexPrice',0)),'global_long_short_ratio':float(ls['longShortRatio']) if ls else None,'taker_buy_sell_ratio':float(taker['buySellRatio']) if taker else None,'optional_history_available':bool(hist)}
def structure(c):
    highs=[x['high'] for x in c[-30:]]; lows=[x['low'] for x in c[-30:]]; hi=max(highs[:-1]); lo=min(lows[:-1]); last=c[-1]['close']; prev=c[-2]['close']
    return {'swing_high_30':hi,'swing_low_30':lo,'break_of_structure':'BULLISH' if last>hi else 'BEARISH' if last<lo else 'NONE','last_close':last,'nearest_resistance':hi,'nearest_support':lo,'range_position':round((last-lo)/(hi-lo),4) if hi>lo else None,'momentum_change':'UP' if last>prev else 'DOWN' if last<prev else 'FLAT'}
def multi_timeframe(frames):
    result={}
    for tf,c in frames.items():
        close=[x['close'] for x in c]; fast,slow=ema(close,9),ema(close,21)
        result[tf]={'trend':'BULLISH' if fast and slow and fast[-1]>slow[-1] else 'BEARISH' if fast and slow else 'INSUFFICIENT_DATA','rsi':rsi(close)}
    votes=[v['trend'] for v in result.values() if v['trend']!='INSUFFICIENT_DATA']
    return {'timeframes':result,'alignment':'BULLISH' if votes and votes.count('BULLISH')/len(votes)>=.67 else 'BEARISH' if votes and votes.count('BEARISH')/len(votes)>=.67 else 'MIXED'}
def regime(c):
    close=[x['close'] for x in c]; returns=[close[i]/close[i-1]-1 for i in range(1,len(close)) if close[i-1]]; vol=pstdev(returns[-30:])*100 if len(returns)>=2 else 0
    e1,e2=ema(close,20),ema(close,50); trend='BULLISH' if e1 and e2 and e1[-1]>e2[-1] else 'BEARISH' if e1 and e2 else 'UNKNOWN'
    return {'regime':'HIGH_VOLATILITY' if vol>1.5 else 'TRENDING_'+trend if trend!='UNKNOWN' else 'RANGE','realized_volatility_pct_per_bar':round(vol,4),'trend':trend}
def risk_plan(entry,stop,risk_usd):
    if entry<=0 or stop<=0 or entry==stop or risk_usd<=0:raise ValueError('Entry, stop and risk must be positive; stop must differ from entry')
    distance=abs(entry-stop); qty=risk_usd/distance; direction='LONG' if stop<entry else 'SHORT'
    return {'direction':direction,'entry':entry,'stop':stop,'risk_budget':risk_usd,'quantity':round(qty,8),'notional':round(qty*entry,2),'risk_reward_targets':{'1R':round(entry+(distance if direction=='LONG' else -distance),8),'2R':round(entry+(2*distance if direction=='LONG' else -2*distance),8),'3R':round(entry+(3*distance if direction=='LONG' else -3*distance),8)},'mode':'PAPER_ONLY'}
def backtest(c,fast=9,slow=21,fee_bps=10):
    close=[x['close'] for x in c]; f,s=ema(close,fast),ema(close,slow)
    if not f or not s:return {'trades':0,'reason':'insufficient candles','mode':'PAPER_ONLY'}
    pos=0;entry=0;returns=[];equity=1;peak=1;maxdd=0
    for i in range(slow,len(close)):
        signal=1 if f[i-fast]>s[i-slow] else -1
        if pos and signal!=pos:
            ret=pos*(close[i]/entry-1)-2*fee_bps/10000;returns.append(ret);equity*=1+ret;peak=max(peak,equity);maxdd=max(maxdd,(peak-equity)/peak);pos=0
        if not pos:pos=signal;entry=close[i]
    wins=[x for x in returns if x>0];losses=[x for x in returns if x<0];gw=sum(wins);gl=abs(sum(losses))
    return {'trades':len(returns),'win_rate_pct':round(len(wins)/len(returns)*100,2) if returns else 0,'net_return_pct':round((equity-1)*100,2),'profit_factor':round(gw/gl,3) if gl else None,'max_drawdown_pct':round(maxdd*100,2),'fees_bps_per_side':fee_bps,'method':'EMA crossover close-to-close; simplified; no slippage; open final position excluded','mode':'PAPER_ONLY'}
def technical(c):
    close=[x['close'] for x in c];f,s=ema(close,9),ema(close,21)
    return {'ema_9':f[-1] if f else None,'ema_21':s[-1] if s else None,'rsi_14':rsi(close),'macd':macd(close),'atr_14':atr(c),'bollinger':bollinger(close),'vwap':vwap(c),'obv':obv(c),'volume_profile':volume_profile(c),'stochastic':stochastic(c),'directional_index':directional_index(c),'supertrend':supertrend(c),'smart_money':smart_money(c),'structure':structure(c),'regime':regime(c)}
def explain_pre_explosion(result):
    ev=result.get('evidence',{}); positives=[k.replace('_',' ') for k,v in ev.items() if v>=10]; negatives=[k.replace('_',' ') for k,v in ev.items() if v==0]
    return {'summary':f"{result['classification']} research score {result['score']}/100 for {result['symbol']}.",'supporting_evidence':positives,'missing_or_weak_evidence':negatives,'caveat':'This is a deterministic explanation of heuristic inputs, not an AI prediction. Confirm order-book and derivatives context independently.','invalidation':'Reassess if price loses the recent swing support or volume momentum fades.'}
def whale_prints(trades,minimum_quote=100000):
    big=[t for t in trades if t['quote']>=minimum_quote]
    return {'threshold_quote':minimum_quote,'large_trade_count':len(big),'large_trades':big[:100],'note':'Large public aggregate trades only; this is not wallet identity or on-chain whale tracking.'}

def vwap(c):
    den=sum(x['volume'] for x in c);num=sum(((x['high']+x['low']+x['close'])/3)*x['volume'] for x in c)
    return {'vwap':round(num/den,8) if den else None,'last_price':c[-1]['close'] if c else None,'above_vwap':c[-1]['close']>num/den if den else None}
def obv(c):
    total=0;series=[]
    for i,x in enumerate(c):
        if i and x['close']>c[i-1]['close']:total+=x['volume']
        elif i and x['close']<c[i-1]['close']:total-=x['volume']
        series.append(total)
    return {'obv':round(total,4),'obv_change_20':round(series[-1]-series[-21],4) if len(series)>20 else None}
def volume_profile(c,bins=24):
    if not c:return {'poc':None,'bins':[]}
    lo=min(x['low'] for x in c);hi=max(x['high'] for x in c);step=(hi-lo)/bins if hi>lo else 1
    levels=[0.0]*bins
    for x in c:
        idx=min(bins-1,max(0,int((x['close']-lo)/step)));levels[idx]+=x['volume']
    best=max(range(bins),key=lambda i:levels[i])
    return {'poc':round(lo+(best+.5)*step,8),'poc_volume':round(levels[best],4),'bins': [{'price':round(lo+(i+.5)*step,8),'volume':round(v,4)} for i,v in enumerate(levels)]}
def stochastic(c,p=14):
    if len(c)<p:return {'k':None,'d':None}
    vals=[]
    for i in range(len(c)-p+1,len(c)+1):
        z=c[i-p:i];high=max(x['high'] for x in z);low=min(x['low'] for x in z);vals.append((c[i-1]['close']-low)/(high-low)*100 if high>low else 50)
    return {'k':round(vals[-1],2),'d':round(sum(vals[-3:])/min(3,len(vals)),2)}
def directional_index(c,p=14):
    if len(c)<p+2:return {'adx':None,'plus_di':None,'minus_di':None}
    trs=[];plus=[];minus=[]
    for i in range(1,len(c)):
        cur,prev=c[i],c[i-1];trs.append(max(cur['high']-cur['low'],abs(cur['high']-prev['close']),abs(cur['low']-prev['close'])))
        up=cur['high']-prev['high'];down=prev['low']-cur['low'];plus.append(up if up>down and up>0 else 0);minus.append(down if down>up and down>0 else 0)
    tr=sum(trs[-p:]);pd=sum(plus[-p:]);md=sum(minus[-p:]);pdi=100*pd/tr if tr else 0;mdi=100*md/tr if tr else 0;dx=100*abs(pdi-mdi)/(pdi+mdi) if pdi+mdi else 0
    return {'adx':round(dx,2),'plus_di':round(pdi,2),'minus_di':round(mdi,2),'note':'Single-window directional index approximation, not Wilder-smoothed ADX.'}

def smart_money(c):
    if len(c)<10:return {'status':'INSUFFICIENT_DATA'}
    highs=[];lows=[]
    for i in range(2,len(c)-2):
        if c[i]['high']>max(x['high'] for x in c[i-2:i]+c[i+1:i+3]):highs.append((i,c[i]['high']))
        if c[i]['low']<min(x['low'] for x in c[i-2:i]+c[i+1:i+3]):lows.append((i,c[i]['low']))
    last=c[-1];prior_high=highs[-1][1] if highs else max(x['high'] for x in c[:-1]);prior_low=lows[-1][1] if lows else min(x['low'] for x in c[:-1])
    bos='BULLISH' if last['close']>prior_high else 'BEARISH' if last['close']<prior_low else 'NONE'
    fvg=[]
    for i in range(2,len(c)):
        if c[i]['low']>c[i-2]['high']:fvg.append({'type':'BULLISH_FVG','low':c[i-2]['high'],'high':c[i]['low'],'candle_index':i})
        elif c[i]['high']<c[i-2]['low']:fvg.append({'type':'BEARISH_FVG','low':c[i]['high'],'high':c[i-2]['low'],'candle_index':i})
    hi=max(x['high'] for x in c[-50:]);lo=min(x['low'] for x in c[-50:]);mid=(hi+lo)/2
    eqh=[p for _,p in highs[-8:] if sum(abs(p-q)/p<.001 for _,q in highs[-8:])>=2]
    eql=[p for _,p in lows[-8:] if sum(abs(p-q)/p<.001 for _,q in lows[-8:])>=2]
    return {'structure_break':bos,'last_confirmed_swing_high':highs[-1][1] if highs else None,'last_confirmed_swing_low':lows[-1][1] if lows else None,'equal_high_candidates':sorted(set(round(x,8) for x in eqh)),'equal_low_candidates':sorted(set(round(x,8) for x in eql)),'recent_fair_value_gaps':fvg[-10:],'range_high_50':hi,'range_low_50':lo,'range_midpoint':mid,'premium_discount':'PREMIUM' if last['close']>mid else 'DISCOUNT','note':'Rule-based OHLC approximations; not institutional order-flow or verified smart-money positioning.'}
def supertrend(c,p=10,mult=3):
    if len(c)<p+2:return {'value':None,'direction':'INSUFFICIENT_DATA'}
    ranges=[]
    for i in range(1,len(c)):
        x,prev=c[i],c[i-1];ranges.append(max(x['high']-x['low'],abs(x['high']-prev['close']),abs(x['low']-prev['close'])))
    a=sum(ranges[-p:])/p;x=c[-1];mid=(x['high']+x['low'])/2;upper=mid+mult*a;lower=mid-mult*a
    return {'upper_band':round(upper,8),'lower_band':round(lower,8),'atr':round(a,8),'direction':'BULLISH' if x['close']>=mid else 'BEARISH','note':'Single-bar ATR band approximation, not recursively smoothed Supertrend.'}
