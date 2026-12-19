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
def derivatives(oi,funding):
    return {'open_interest_contracts':float(oi.get('openInterest',0)),'funding_rate':float(funding.get('lastFundingRate',0)),'next_funding_time':funding.get('nextFundingTime'),'mark_price':float(funding.get('markPrice',0)),'index_price':float(funding.get('indexPrice',0))}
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
    return {'ema_9':f[-1] if f else None,'ema_21':s[-1] if s else None,'rsi_14':rsi(close),'macd':macd(close),'atr_14':atr(c),'bollinger':bollinger(close),'structure':structure(c),'regime':regime(c)}
def explain_pre_explosion(result):
    ev=result.get('evidence',{}); positives=[k.replace('_',' ') for k,v in ev.items() if v>=10]; negatives=[k.replace('_',' ') for k,v in ev.items() if v==0]
    return {'summary':f"{result['classification']} research score {result['score']}/100 for {result['symbol']}.",'supporting_evidence':positives,'missing_or_weak_evidence':negatives,'caveat':'This is a deterministic explanation of heuristic inputs, not an AI prediction. Confirm order-book and derivatives context independently.','invalidation':'Reassess if price loses the recent swing support or volume momentum fades.'}
def whale_prints(trades,minimum_quote=100000):
    big=[t for t in trades if t['quote']>=minimum_quote]
    return {'threshold_quote':minimum_quote,'large_trade_count':len(big),'large_trades':big[:100],'note':'Large public aggregate trades only; this is not wallet identity or on-chain whale tracking.'}
