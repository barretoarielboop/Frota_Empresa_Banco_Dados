"""
API do Sistema de Gestão de Frota de Caminhões.

Rodar (na pasta do projeto):   py -m uvicorn app.main:app      (Linux/Mac: python3 -m uvicorn app.main:app)
Abrir no navegador:            http://localhost:8000
Documentação automática:       http://localhost:8000/docs
"""
from decimal import Decimal

import pymysql
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.db import RAIZ
from app.deps import get_conn  # noqa: F401  (reexportado para os testes)
from app.erros import traduz
from app.rotas import cadastros, painel

app = FastAPI(title="Frota de Caminhões — Tema 28", version="1.0",
              description="Viagens, abastecimentos, multas e manutenção, com regras garantidas pelo MySQL.")


@app.exception_handler(pymysql.MySQLError)
async def erro_mysql(request: Request, e: pymysql.MySQLError):
    return JSONResponse(status_code=422, content={"erro": traduz(e), "codigo_mysql": e.args[0] if e.args else None})


# Decimal do MySQL vira número no JSON
import fastapi.encoders as _enc  # noqa: E402
_enc.ENCODERS_BY_TYPE[Decimal] = float

app.include_router(cadastros.r)
app.include_router(painel.r)
try:
    from app.rotas import robo
    app.include_router(robo.r)
except ImportError:   # robô ainda não instalado
    pass

app.mount("/", StaticFiles(directory=RAIZ / "static", html=True), name="static")
