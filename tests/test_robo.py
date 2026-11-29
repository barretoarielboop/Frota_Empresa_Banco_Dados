"""Testes do robô: estrutura do relatório, isolamento do banco principal e autoverificação."""
import pytest

from app.db import BANCO_PRINCIPAL, conectar
from app.robo import executar
from app.robo.base import Verificador

TABELAS = ["caminhao", "motorista", "viagem", "abastecimento", "multa", "manutencao"]


def contagens(banco):
    c = conectar(banco)
    with c.cursor() as cur:
        r = {}
        for t in TABELAS:
            cur.execute(f"SELECT COUNT(*) n, COALESCE(MAX({t}_id),0) mx FROM {t}")
            r[t] = cur.fetchone()
    c.close()
    return r


def test_verificador_reprova_expectativa_errada():
    v = Verificador()
    v.registra("controle", "esperado erro 1644", esperado=("erro", 1644), obtido=("ok", None))
    v.registra("controle", "esperado ok", esperado=("ok", "x"), obtido=("ok", "x"))
    assert [c["passou"] for c in v.casos] == [False, True]


@pytest.fixture(scope="module")
def relatorio():
    antes = contagens(BANCO_PRINCIPAL)
    passos = []
    rel = executar("leve", progresso=lambda etapa, pct: passos.append((etapa, pct)))
    depois = contagens(BANCO_PRINCIPAL)
    return rel, antes, depois, passos


def test_relatorio_tem_quatro_etapas_e_nota(relatorio):
    rel = relatorio[0]
    assert [e["nome"] for e in rel["etapas"]] == ["Integridade", "Concorrência", "Carga", "Consultas e índices"]
    assert 0 <= rel["nota"] <= 100
    for e in rel["etapas"]:
        assert e["status"] in ("verde", "amarelo", "vermelho") and 0 <= e["nota"] <= 100 and e["detalhes"]


def test_banco_principal_intacto(relatorio):
    _, antes, depois, _ = relatorio
    assert antes == depois


def test_integridade_todos_os_casos_passam(relatorio):
    integ = relatorio[0]["etapas"][0]
    falhas = [c for c in integ["detalhes"] if not c["passou"]]
    assert not falhas, falhas
    assert len(integ["detalhes"]) >= 30


def test_concorrencia_um_vencedor(relatorio):
    conc = relatorio[0]["etapas"][1]
    reserva = next(d for d in conc["detalhes"] if d["cenario"].startswith("Reserva simultânea"))
    assert reserva["sucessos"] == 1 and reserva["erros_inesperados"] == 0


def test_carga_sem_violacao_de_regras(relatorio):
    carga = relatorio[0]["etapas"][2]
    resumo = carga["resumo"]
    assert resumo["violacoes_de_regra"] == 0 and resumo["operacoes"] > 0 and resumo["vazao_ops"] > 0


def test_progresso_informado(relatorio):
    passos = relatorio[3]
    assert passos and passos[-1][1] == 100


def test_rota_do_robo_executa_e_guarda_historico(monkeypatch, banco):
    import time
    from fastapi.testclient import TestClient
    from app.main import app
    from app.rotas import robo as rota
    monkeypatch.setattr(rota, "BANCO_HISTORICO", banco)       # não grava no banco principal durante o teste
    cli = TestClient(app)
    r = cli.post("/api/robo/executar?intensidade=leve")
    assert r.status_code == 202
    assert cli.post("/api/robo/executar?intensidade=leve").status_code == 409   # já está rodando
    for _ in range(240):
        st = cli.get("/api/robo/status").json()
        if not st["rodando"]:
            break
        time.sleep(0.5)
    assert st["pct"] == 100 and st["relatorio"]["nota"] >= 0
    hist = cli.get("/api/robo/historico").json()
    assert hist and hist[0]["nota"] == st["relatorio"]["nota"]
    det = cli.get(f"/api/robo/historico/{hist[0]['execucao_id']}").json()
    assert len(det["relatorio"]["etapas"]) == 4


def test_intensidade_invalida(banco):
    from fastapi.testclient import TestClient
    from app.main import app
    assert TestClient(app).post("/api/robo/executar?intensidade=extremo").status_code == 422
