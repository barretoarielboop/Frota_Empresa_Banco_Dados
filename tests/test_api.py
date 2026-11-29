"""Testes da API (usam o banco frota_pytest criado em conftest.py)."""
import pytest
from fastapi.testclient import TestClient

from app.db import conectar
from app.main import app, get_conn


@pytest.fixture
def cliente(banco):
    """Uma conexão por teste, compartilhada pelas requisições; tudo é desfeito no fim."""
    c = conectar(banco)
    c.commit = lambda: None   # a API "confirma", mas no teste tudo fica numa transação só
    def conn_teste():
        yield c
    app.dependency_overrides[get_conn] = conn_teste
    yield TestClient(app)
    app.dependency_overrides.clear()
    c.rollback()
    c.close()


def test_lista_caminhoes(cliente):
    r = cliente.get("/api/caminhoes")
    assert r.status_code == 200
    placas = [c["placa"] for c in r.json()]
    assert "TST1A11" in placas and "km_atual" in r.json()[0]


def test_cadastra_motorista_com_acento(cliente):
    r = cliente.post("/api/motoristas", json={"nome": "Genivaldo Feitosa Góis", "cpf": "22453832301",
                                              "cnh_numero": "80000000555", "cnh_categoria": "E",
                                              "cnh_validade": "2030-01-01", "data_admissao": "2026-01-02"})
    assert r.status_code == 201, r.text
    assert r.json()["nome"] == "Genivaldo Feitosa Góis"


def test_viagem_com_data_do_formulario_html(cliente):
    # formato enviado por <input type="datetime-local">
    r = cliente.post("/api/viagens", json={"caminhao_id": 2, "motorista_id": 2, "saida": "2026-11-20T08:30",
                                           "km_saida": 5000, "origem": "Aracaju", "destino": "Maceió", "carga_kg": 9000})
    assert r.status_code == 201, r.text
    assert r.json()["chegada"] is None


def test_regra_do_banco_vira_mensagem_legivel(cliente):
    r = cliente.post("/api/viagens", json={"caminhao_id": 1, "motorista_id": 4, "saida": "2026-11-10T10:00",
                                           "chegada": "2026-11-10T14:00", "km_saida": 1300, "km_chegada": 1400,
                                           "origem": "Aracaju", "destino": "Recife", "carga_kg": 0})
    assert r.status_code == 422
    assert "já está em viagem" in r.json()["erro"]


def test_check_vira_mensagem_legivel(cliente):
    r = cliente.post("/api/caminhoes", json={"placa": "AB12345", "renavam": "90000000999", "marca": "X", "modelo": "Y",
                                             "ano": 2022, "tipo": "truck", "capacidade_tanque_l": 300,
                                             "carga_max_kg": 14000, "categoria_cnh_exigida": "C",
                                             "data_aquisicao": "2024-01-01"})
    assert r.status_code == 422
    assert "placa" in r.json()["erro"].lower()


def test_placa_duplicada_mensagem(cliente):
    r = cliente.post("/api/caminhoes", json={"placa": "TST1A11", "renavam": "90000000998", "marca": "X", "modelo": "Y",
                                             "ano": 2022, "tipo": "truck", "capacidade_tanque_l": 300,
                                             "carga_max_kg": 14000, "categoria_cnh_exigida": "C",
                                             "data_aquisicao": "2024-01-01"})
    assert r.status_code == 422 and "já existe" in r.json()["erro"].lower()


def test_multa_identifica_condutor_pela_api(cliente):
    r = cliente.post("/api/multas", json={"auto_infracao": "API001", "caminhao_id": 1,
                                          "data_hora_infracao": "2026-11-10T09:15", "enquadramento": "CTB art. 218, I",
                                          "descricao": "Velocidade", "gravidade": "media", "data_notificacao": "2026-11-20"})
    assert r.status_code == 201, r.text
    j = r.json()
    assert j["condutor"] == "José Ribeiro" and j["condutor_auto"] == 1 and j["valor"] == 130.16


def test_encerrar_viagem(cliente):
    r = cliente.post("/api/viagens", json={"caminhao_id": 4, "motorista_id": 2, "saida": "2026-11-21T08:00",
                                           "km_saida": 100, "origem": "Aracaju", "destino": "Lagarto", "carga_kg": 0})
    vid = r.json()["viagem_id"]
    r = cliente.patch(f"/api/viagens/{vid}/encerrar", json={"chegada": "2026-11-21T10:00", "km_chegada": 180})
    assert r.status_code == 200, r.text
    assert r.json()["km_chegada"] == 180


def test_painel(cliente):
    r = cliente.get("/api/painel")
    assert r.status_code == 200
    j = r.json()
    for k in ("caminhoes_ativos", "viagens_em_andamento", "multas_abertas", "revisoes_vencidas", "alertas_consumo"):
        assert k in j


def test_relatorios(cliente):
    for nome in ("consumo", "revisoes", "custo-km", "multas-abertas"):
        assert cliente.get(f"/api/relatorios/{nome}").status_code == 200


def test_entrada_invalida_422(cliente):
    r = cliente.post("/api/viagens", json={"caminhao_id": "abc"})
    assert r.status_code == 422
