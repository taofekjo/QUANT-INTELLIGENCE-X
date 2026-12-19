from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routers import markets,scanner
from app.routers.intelligence import router as intelligence_router
import os
app=FastAPI(title='QUANT INTELLIGENCE X',version='1.0.0',description='Multi-engine crypto market intelligence. PAPER TRADING ONLY; no live order execution.')
app.add_middleware(CORSMiddleware,allow_origins=os.getenv('CORS_ORIGINS','http://localhost:5173').split(','),allow_methods=['GET'],allow_headers=['*'])
app.include_router(markets.router,prefix='/api/v1')
app.include_router(scanner.router,prefix='/api/v1')
app.include_router(intelligence_router,prefix='/api/v1')
@app.get('/api/v1/health')
def health():return {'status':'ok','trading_mode':'PAPER_ONLY','engines':['pre_explosion','technical','order_flow','liquidity','derivatives','market_structure','multi_timeframe','market_regime','risk','backtesting']}
@app.get('/')
def root():return {'name':'QUANT INTELLIGENCE X','version':'1.0.0','trading_mode':'PAPER_ONLY'}
