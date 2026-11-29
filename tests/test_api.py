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
    cli = TestClient(app)
    cli.app_state_conn = c        # para os testes consultarem o banco direto, na mesma transação
    yield cli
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


# ---------------------------------------------------------------- editar e excluir (CRUD completo)
CAM_NOVO = {"placa": "QWE1R23", "renavam": "90000000777", "marca": "Scania", "modelo": "R 450", "ano": 2024,
            "tipo": "cavalo_mecanico", "capacidade_tanque_l": 700, "carga_max_kg": 48000,
            "categoria_cnh_exigida": "E", "data_aquisicao": "2026-01-01"}


def test_editar_caminhao_grava_no_banco(cliente):
    cid = cliente.post("/api/caminhoes", json=CAM_NOVO).json()["caminhao_id"]
    r = cliente.put(f"/api/caminhoes/{cid}", json={**CAM_NOVO, "modelo": "R 540", "status": "baixado"})
    assert r.status_code == 200, r.text
    assert r.json()["modelo"] == "R 540" and r.json()["status"] == "baixado"
    with cliente.app_state_conn.cursor() as c:
        c.execute("SELECT modelo, status FROM caminhao WHERE caminhao_id=%s", (cid,))
        assert c.fetchone() == {"modelo": "R 540", "status": "baixado"}


def test_excluir_caminhao_sem_historico(cliente):
    cid = cliente.post("/api/caminhoes", json=CAM_NOVO).json()["caminhao_id"]
    assert cliente.delete(f"/api/caminhoes/{cid}").status_code == 200
    with cliente.app_state_conn.cursor() as c:
        c.execute("SELECT COUNT(*) n FROM caminhao WHERE caminhao_id=%s", (cid,))
        assert c.fetchone()["n"] == 0


def test_excluir_caminhao_com_historico_recusado(cliente):
    r = cliente.delete("/api/caminhoes/1")
    assert r.status_code == 422 and "não é possível excluir" in r.json()["erro"].lower()


def test_excluir_inexistente_404(cliente):
    for ent in ("caminhoes", "motoristas", "viagens", "abastecimentos", "multas", "manutencoes"):
        assert cliente.delete(f"/api/{ent}/999999").status_code == 404, ent


def test_editar_motorista_cpf_invalido(cliente):
    m = cliente.get("/api/motoristas").json()[0]
    dados = {k: m[k] for k in ("nome", "cpf", "cnh_numero", "cnh_categoria", "cnh_validade", "data_admissao")}
    r = cliente.put(f"/api/motoristas/{m['motorista_id']}", json={**dados, "cpf": "52998224726", "ativo": True})
    assert r.status_code == 422 and "CPF" in r.json()["erro"]


def test_desligar_motorista(cliente):
    m = cliente.get("/api/motoristas").json()[0]
    dados = {k: m[k] for k in ("nome", "cpf", "cnh_numero", "cnh_categoria", "cnh_validade", "data_admissao")}
    r = cliente.put(f"/api/motoristas/{m['motorista_id']}", json={**dados, "ativo": False})
    assert r.status_code == 200 and r.json()["ativo"] == 0


def test_editar_viagem_para_horario_sobreposto_recusado(cliente):
    v = cliente.post("/api/viagens", json={"caminhao_id": 1, "motorista_id": 4, "saida": "2026-11-11T08:00",
                                           "chegada": "2026-11-11T10:00", "km_saida": 1300, "km_chegada": 1400,
                                           "origem": "A", "destino": "B"}).json()
    r = cliente.put(f"/api/viagens/{v['viagem_id']}", json={"caminhao_id": 1, "motorista_id": 4, "saida": "2026-11-10T11:00",
                                                           "chegada": "2026-11-10T13:00", "km_saida": 1300, "km_chegada": 1400,
                                                           "origem": "A", "destino": "B"})
    assert r.status_code == 422 and "já está em viagem" in r.json()["erro"]


def test_editar_e_excluir_viagem(cliente):
    v = cliente.post("/api/viagens", json={"caminhao_id": 1, "motorista_id": 4, "saida": "2026-11-11T08:00",
                                           "chegada": "2026-11-11T10:00", "km_saida": 1300, "km_chegada": 1400,
                                           "origem": "A", "destino": "B"}).json()
    r = cliente.put(f"/api/viagens/{v['viagem_id']}", json={"caminhao_id": 1, "motorista_id": 4, "saida": "2026-11-11T08:00",
                                                           "chegada": "2026-11-11T10:30", "km_saida": 1300, "km_chegada": 1420,
                                                           "origem": "A", "destino": "Recife"})
    assert r.status_code == 200 and r.json()["destino"] == "Recife" and r.json()["km_chegada"] == 1420
    assert cliente.delete(f"/api/viagens/{v['viagem_id']}").status_code == 200


def test_excluir_viagem_com_multa_recusado(cliente):
    cliente.post("/api/multas", json={"auto_infracao": "API050", "caminhao_id": 1, "data_hora_infracao": "2026-11-10T09:15",
                                     "enquadramento": "CTB art. 218, I", "descricao": "x", "gravidade": "media",
                                     "data_notificacao": "2026-11-20"})
    vid = [v for v in cliente.get("/api/viagens?caminhao_id=1").json() if v["saida"].startswith("2026-11-10T08:00")][0]["viagem_id"]
    r = cliente.delete(f"/api/viagens/{vid}")
    assert r.status_code == 422 and "multa" in r.json()["erro"].lower()


def test_editar_e_excluir_abastecimento(cliente):
    a = cliente.post("/api/abastecimentos", json={"caminhao_id": 2, "motorista_id": 2, "data_hora": "2026-11-12T09:00",
                                                  "combustivel": "diesel_s10", "litros": 100, "preco_litro": 6.0,
                                                  "km_odometro": 10, "posto": "P"}).json()
    base = {"caminhao_id": 2, "motorista_id": 2, "data_hora": "2026-11-12T09:00", "combustivel": "diesel_s10",
            "preco_litro": 6.0, "km_odometro": 10, "posto": "P"}
    assert cliente.put(f"/api/abastecimentos/{a['abastecimento_id']}", json={**base, "litros": 999}).status_code == 422
    r = cliente.put(f"/api/abastecimentos/{a['abastecimento_id']}", json={**base, "litros": 150})
    assert r.status_code == 200 and r.json()["valor_total"] == 900.0
    assert cliente.delete(f"/api/abastecimentos/{a['abastecimento_id']}").status_code == 200


def test_editar_e_excluir_multa(cliente):
    m = cliente.post("/api/multas", json={"auto_infracao": "API060", "caminhao_id": 1, "data_hora_infracao": "2026-11-10T09:15",
                                          "enquadramento": "CTB art. 218, I", "descricao": "x", "gravidade": "media",
                                          "data_notificacao": "2026-11-20"}).json()
    r = cliente.put(f"/api/multas/{m['multa_id']}", json={"auto_infracao": "API060", "caminhao_id": 1, "motorista_id": 4,
                                                         "data_hora_infracao": "2026-11-10T09:15", "enquadramento": "CTB art. 167",
                                                         "descricao": "Cinto", "gravidade": "grave", "data_notificacao": "2026-11-20",
                                                         "situacao": "indicada"})
    j = r.json()
    assert r.status_code == 200 and j["valor"] == 195.23 and j["condutor"] == "Carlos Lima" and j["condutor_auto"] == 0
    assert cliente.delete(f"/api/multas/{m['multa_id']}").status_code == 200


def test_editar_e_excluir_manutencao(cliente):
    mn = cliente.post("/api/manutencoes", json={"caminhao_id": 4, "tipo": "corretiva", "data_entrada": "2026-11-14",
                                                "km_caminhao": 100, "descricao": "x", "oficina": "y"}).json()
    assert [c for c in cliente.get("/api/caminhoes").json() if c["caminhao_id"] == 4][0]["status"] == "em_manutencao"
    r = cliente.put(f"/api/manutencoes/{mn['manutencao_id']}", json={"caminhao_id": 4, "tipo": "corretiva", "data_entrada": "2026-11-14",
                                                                    "km_caminhao": 100, "descricao": "Troca de embreagem",
                                                                    "oficina": "y", "custo": 3500})
    assert r.status_code == 200 and r.json()["descricao"] == "Troca de embreagem"
    assert cliente.delete(f"/api/manutencoes/{mn['manutencao_id']}").status_code == 200
    assert [c for c in cliente.get("/api/caminhoes").json() if c["caminhao_id"] == 4][0]["status"] == "ativo"
