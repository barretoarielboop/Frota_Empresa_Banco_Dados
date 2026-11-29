"""Rotas do robô de testes: dispara em segundo plano, acompanha o progresso e guarda o histórico."""
import json
import threading
import time
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from app.db import BANCO_PRINCIPAL, conectar

r = APIRouter(prefix="/api/robo")
BANCO_HISTORICO = BANCO_PRINCIPAL          # só o relatório vai para o banco principal

_trava = threading.Lock()
_estado = {"rodando": False, "etapa": "", "pct": 0, "intensidade": None, "inicio": None, "relatorio": None, "erro": None}


def _salvar(rel: dict) -> int:
    conn = conectar(BANCO_HISTORICO)
    try:
        with conn.cursor() as c:
            c.execute("INSERT INTO robo_execucao (intensidade, nota, duracao_s, relatorio) VALUES (%s,%s,%s,%s)",
                      (rel["intensidade"], rel["nota"], rel["duracao_s"], json.dumps(rel, ensure_ascii=False, default=str)))
            novo = c.lastrowid
        conn.commit()
        return novo
    finally:
        conn.close()


def _trabalho(intensidade: str):
    from app.robo import executar

    def progresso(etapa, pct):
        _estado.update(etapa=etapa, pct=pct)
    try:
        rel = executar(intensidade, progresso=progresso)
        rel["execucao_id"] = _salvar(rel)
        _estado.update(relatorio=rel, pct=100, etapa="Concluído")
    except Exception as e:      # noqa: BLE001
        _estado.update(erro=f"{type(e).__name__}: {e}", etapa="Falhou")
    finally:
        _estado["rodando"] = False


@r.post("/executar", status_code=202)
def executar_robo(intensidade: Literal["leve", "medio", "pesado"] = "leve"):
    with _trava:
        if _estado["rodando"]:
            raise HTTPException(409, detail="O robô já está rodando; aguarde terminar")
        _estado.update(rodando=True, etapa="Iniciando", pct=0, intensidade=intensidade, inicio=time.time(),
                       relatorio=None, erro=None)
    threading.Thread(target=_trabalho, args=(intensidade,), daemon=True).start()
    return {"mensagem": "Robô iniciado", "intensidade": intensidade}


@r.get("/status")
def status_robo():
    est = dict(_estado)
    est["decorrido_s"] = round(time.time() - est["inicio"], 1) if est["inicio"] else 0
    return JSONResponse(json.loads(json.dumps(est, default=str)))


@r.get("/historico")
def historico():
    conn = conectar(BANCO_HISTORICO)
    try:
        with conn.cursor() as c:
            c.execute("SELECT execucao_id, iniciado_em, intensidade, nota, duracao_s FROM robo_execucao "
                      "ORDER BY execucao_id DESC LIMIT 30")
            return c.fetchall()
    finally:
        conn.close()


@r.get("/historico/{execucao_id}")
def historico_detalhe(execucao_id: int):
    conn = conectar(BANCO_HISTORICO)
    try:
        with conn.cursor() as c:
            c.execute("SELECT * FROM robo_execucao WHERE execucao_id=%s", (execucao_id,))
            linha = c.fetchone()
    finally:
        conn.close()
    if not linha:
        raise HTTPException(404, detail="Execução não encontrada")
    linha["relatorio"] = json.loads(linha["relatorio"])
    return linha
