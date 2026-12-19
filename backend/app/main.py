from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routers import markets, scanner
import os
app=FastAPI(title='QUANT INTELLIGENCE X API',version='0.1.0',description='Public market research API; paper-only.')
app.add_middleware(CORSMiddleware,allow_origins=os.getenv('CORS_ORIGINS','http://localhost:5173').split(','),allow_methods=['GET'],allow_headers=['*'])
app.include_router(markets.router,prefix='/api/v1')
app.include_router(scanner.router,prefix='/api/v1')
@app.get('/api/v1/health')
def health(): return {'status':'ok','trading_mode':'PAPER_ONLY'}
@app.get('/')
def root(): return {'name':'QUANT INTELLIGENCE X','trading_mode':'PAPER_ONLY'}
