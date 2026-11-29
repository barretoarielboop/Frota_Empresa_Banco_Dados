"""Testes das regras do banco (tipos, restrições e gatilhos)."""
import threading

from app.db import conectar
from tests.conftest import erro, um

V = "INSERT INTO viagem (caminhao_id,motorista_id,saida,chegada,km_saida,km_chegada,origem,destino,carga_kg) VALUES (%s,%s,%s,%s,%s,%s,'A','B',%s)"
A = "INSERT INTO abastecimento (caminhao_id,motorista_id,data_hora,combustivel,litros,preco_litro,km_odometro,posto) VALUES (%s,%s,%s,%s,%s,%s,%s,'Posto')"
M = "INSERT INTO multa (auto_infracao,caminhao_id,data_hora_infracao,enquadramento,descricao,gravidade,fator,data_notificacao) VALUES (%s,%s,%s,'CTB art. 218, I','teste',%s,%s,%s)"
CAM = "INSERT INTO caminhao (placa,renavam,marca,modelo,ano,tipo,capacidade_tanque_l,carga_max_kg,categoria_cnh_exigida,data_aquisicao) VALUES (%s,%s,'X','Y',2022,'truck',300,14000,'C','2024-01-01')"
MOT = "INSERT INTO motorista (nome,cpf,cnh_numero,cnh_categoria,cnh_validade,data_admissao) VALUES ('X',%s,%s,'C','2029-01-01','2024-01-01')"


# ---------------------------------------------------------------- tipos e restrições declarativas
def test_placa_fora_do_padrao_recusada(conn):
    assert erro(conn, CAM, ("AB12345", "90000000101"))[0] == 3819          # CHECK violado

def test_placa_minuscula_recusada(conn):
    assert erro(conn, CAM, ("abc1d23", "90000000102"))[0] == 3819

def test_placa_mercosul_aceita(conn):
    assert erro(conn, CAM, ("RIO2A18", "90000000103")) is None

def test_placa_duplicada_recusada(conn):
    assert erro(conn, CAM, ("TST1A11", "90000000104"))[0] == 1062          # UNIQUE

def test_cpf_digito_invalido_recusado(conn):
    e = erro(conn, MOT, ("52998224726", "80000000101"))
    assert e[0] == 1644 and "CPF" in e[1]                                   # SIGNAL 45000

def test_cpf_repetido_111_recusado(conn):
    assert erro(conn, MOT, ("11111111111", "80000000102"))[0] == 1644

def test_cpf_valido_aceito(conn):
    assert erro(conn, MOT, ("22453832301", "80000000103")) is None

def test_enum_combustivel_invalido(conn):
    assert erro(conn, A, (2, 2, "2026-11-11 09:00", "gasolina", 100, 6.0, 10))[0] == 1265

def test_valor_total_gerado(conn):
    with conn.cursor() as c:
        c.execute(A, (2, 2, "2026-11-11 09:00", "diesel_s10", "200.00", "6.199", 10))
        c.execute("SELECT valor_total FROM abastecimento WHERE abastecimento_id = LAST_INSERT_ID()")
        assert str(c.fetchone()["valor_total"]) == "1239.80"

def test_litros_arredonda_duas_casas(conn):
    with conn.cursor() as c:
        c.execute(A, (2, 2, "2026-11-11 09:00", "diesel_s10", "150.456", "6.0", 10))
        c.execute("SELECT litros FROM abastecimento WHERE abastecimento_id = LAST_INSERT_ID()")
        assert str(c.fetchone()["litros"]) == "150.46"

def test_fk_caminhao_inexistente(conn):
    assert erro(conn, V, (999, 1, "2026-11-12 08:00", "2026-11-12 09:00", 0, 10, 0))[0] == 1452

def test_not_null_motorista(conn):
    assert erro(conn, V, (2, None, "2026-11-12 08:00", "2026-11-12 09:00", 0, 10, 0))[0] == 1048

def test_chegada_antes_da_saida(conn):
    assert erro(conn, V, (2, 2, "2026-11-12 10:00", "2026-11-12 09:00", 0, 10, 0))[0] == 3819

def test_km_chegada_menor(conn):
    assert erro(conn, V, (2, 2, "2026-11-12 08:00", "2026-11-12 09:00", 100, 50, 0))[0] == 3819

def test_excluir_motorista_com_viagens(conn):
    assert erro(conn, "DELETE FROM motorista WHERE motorista_id = 1")[0] == 1451

# ---------------------------------------------------------------- gatilhos: viagem
def test_caminhao_em_viagens_sobrepostas(conn):
    e = erro(conn, V, (1, 4, "2026-11-10 10:00", "2026-11-10 14:00", 1300, 1400, 0))
    assert e[0] == 1644 and "já está em viagem" in e[1]

def test_motorista_em_dois_caminhoes(conn):
    e = erro(conn, V, (3, 1, "2026-11-10 11:00", "2026-11-10 13:00", 0, 50, 0))
    assert e[0] == 1644 and "motorista" in e[1].lower()

def test_viagem_encostada_aceita(conn):
    assert erro(conn, V, (1, 4, "2026-11-10 12:00", "2026-11-10 13:00", 1300, 1350, 0)) is None

def test_viagem_em_andamento_bloqueia(conn):
    assert erro(conn, V, (2, 2, "2026-11-13 08:00", None, 500, None, 0)) is None
    e = erro(conn, V, (2, 4, "2026-11-14 08:00", "2026-11-14 09:00", 600, 650, 0))
    assert e[0] == 1644

def test_cnh_vencida(conn):
    e = erro(conn, V, (3, 3, "2026-11-12 08:00", "2026-11-12 10:00", 0, 80, 0))
    assert e[0] == 1644 and "vencida" in e[1]

def test_categoria_insuficiente(conn):
    e = erro(conn, V, (3, 2, "2026-11-12 08:00", "2026-11-12 10:00", 0, 80, 0))  # CNH C em cavalo (exige E)
    assert e[0] == 1644 and "categoria" in e[1].lower()

def test_carga_acima_da_capacidade(conn):
    e = erro(conn, V, (2, 2, "2026-11-12 08:00", "2026-11-12 10:00", 0, 80, 20000))  # truck 14 t
    assert e[0] == 1644 and "carga" in e[1].lower()

def test_odometro_regressivo(conn):
    e = erro(conn, V, (1, 1, "2026-11-11 08:00", "2026-11-11 10:00", 900, 950, 0))
    assert e[0] == 1644 and "odômetro" in e[1].lower()

def test_caminhao_em_manutencao_nao_viaja(conn):
    with conn.cursor() as c:
        c.execute("INSERT INTO manutencao (caminhao_id,tipo,data_entrada,km_caminhao,descricao,oficina) VALUES (4,'corretiva','2026-11-14',100,'x','y')")
        c.execute("SELECT status FROM caminhao WHERE caminhao_id=4")
        assert c.fetchone()["status"] == "em_manutencao"
    e = erro(conn, V, (4, 2, "2026-11-15 08:00", "2026-11-15 10:00", 100, 150, 0))
    assert e[0] == 1644 and "indisponível" in e[1]

def test_manutencoes_sobrepostas(conn):
    with conn.cursor() as c:
        c.execute("INSERT INTO manutencao (caminhao_id,tipo,data_entrada,data_saida,km_caminhao,descricao,oficina) VALUES (2,'preventiva','2026-11-20','2026-11-22',100,'x','y')")
    e = erro(conn, "INSERT INTO manutencao (caminhao_id,tipo,data_entrada,data_saida,km_caminhao,descricao,oficina) VALUES (2,'corretiva','2026-11-21','2026-11-21',100,'x','y')")
    assert e[0] == 1644

# ---------------------------------------------------------------- gatilhos: abastecimento
def test_abastecimento_acima_do_tanque(conn):
    e = erro(conn, A, (2, 2, "2026-11-11 09:00", "diesel_s10", 400, 6.0, 10))   # tanque 300 L
    assert e[0] == 1644 and "tanque" in e[1]

def test_abastecimento_odometro_regressivo(conn):
    with conn.cursor() as c:
        c.execute(A, (2, 2, "2026-11-11 09:00", "diesel_s10", 100, 6.0, 5000))
    e = erro(conn, A, (2, 2, "2026-11-11 15:00", "diesel_s10", 100, 6.0, 4000))
    assert e[0] == 1644 and "odômetro" in e[1].lower()

# ---------------------------------------------------------------- multas
def test_multa_identifica_condutor(conn):
    with conn.cursor() as c:
        c.execute(M, ("SE1", 1, "2026-11-10 10:30", "media", 1, "2026-11-13"))
        c.execute("SELECT motorista_id, condutor_auto, valor, pontos, prazo_indicacao FROM multa WHERE auto_infracao='SE1'")
        r = c.fetchone()
    assert r["motorista_id"] == 1 and r["condutor_auto"] == 1
    assert str(r["valor"]) == "130.16" and r["pontos"] == 4 and str(r["prazo_indicacao"]) == "2026-12-13"

def test_multa_no_instante_da_chegada_vai_para_viagem_seguinte(conn):
    with conn.cursor() as c:
        c.execute(V, (1, 4, "2026-11-10 12:00", "2026-11-10 13:00", 1300, 1350, 0))
        c.execute(M, ("SE2", 1, "2026-11-10 12:00", "leve", 1, "2026-11-13"))
        c.execute("SELECT motorista_id FROM multa WHERE auto_infracao='SE2'")
        assert c.fetchone()["motorista_id"] == 4

def test_multa_fora_de_viagem_sem_condutor(conn):
    with conn.cursor() as c:
        c.execute(M, ("SE3", 1, "2026-11-10 23:00", "grave", 1, "2026-11-13"))
        c.execute("SELECT motorista_id, condutor_auto FROM multa WHERE auto_infracao='SE3'")
        r = c.fetchone()
    assert r["motorista_id"] is None and r["condutor_auto"] == 0

def test_multa_gravissima_fator_3(conn):
    with conn.cursor() as c:
        c.execute(M, ("SE4", 1, "2026-11-10 09:00", "gravissima", 3, "2026-11-13"))
        c.execute("SELECT valor, pontos FROM multa WHERE auto_infracao='SE4'")
        r = c.fetchone()
    assert str(r["valor"]) == "880.41" and r["pontos"] == 7

def test_fator_so_em_gravissima(conn):
    assert erro(conn, M, ("SE5", 1, "2026-11-10 09:00", "leve", 3, "2026-11-13"))[0] == 3819

def test_notificacao_antes_da_infracao(conn):
    assert erro(conn, M, ("SE6", 1, "2026-11-10 09:00", "leve", 1, "2026-11-01"))[0] == 3819

# ---------------------------------------------------------------- concorrência
def test_concorrencia_mesmo_caminhao_um_sucesso(banco):
    """10 conexões tentam reservar o mesmo caminhão no mesmo horário ao mesmo tempo."""
    resultados, barreira = [], threading.Barrier(10)
    def tenta(mot):
        c = conectar(banco)
        try:
            barreira.wait()
            with c.cursor() as cur:
                cur.execute(V, (3, mot, "2026-12-01 08:00", "2026-12-01 12:00", 0, 300, 0))
            c.commit(); resultados.append("ok")
        except Exception as e:
            c.rollback(); resultados.append(type(e).__name__)
        finally:
            c.close()
    # motoristas 1 e 4 têm CNH E; o mesmo motorista em várias threads também deve ser barrado
    ts = [threading.Thread(target=tenta, args=(1 if i % 2 else 4,)) for i in range(10)]
    [t.start() for t in ts]; [t.join() for t in ts]
    c = conectar(banco, autocommit=True)
    n = um(c, "SELECT COUNT(*) n FROM viagem WHERE caminhao_id=3 AND saida='2026-12-01 08:00'")["n"]
    with c.cursor() as cur:
        cur.execute("DELETE FROM viagem WHERE caminhao_id=3 AND saida='2026-12-01 08:00'")
    c.close()
    assert resultados.count("ok") == 1 and n == 1


# ---------------------------------------------------------------- lançamentos retroativos (achados pelo robô)
def test_viagem_retroativa_nao_pode_passar_do_km_da_seguinte(conn):
    # já existe viagem 10/11 08:00 saindo com 1000 km; uma viagem lançada antes (09/11) não pode chegar com 1100 km
    e = erro(conn, V, (1, 4, "2026-11-09 08:00", "2026-11-09 12:00", 900, 1100, 0))
    assert e is not None and e[0] == 1644 and "odômetro" in e[1].lower()

def test_viagem_retroativa_coerente_aceita(conn):
    assert erro(conn, V, (1, 4, "2026-11-09 08:00", "2026-11-09 12:00", 800, 990, 0)) is None

def test_abastecimento_retroativo_nao_pode_passar_do_km_do_seguinte(conn):
    with conn.cursor() as c:
        c.execute(A, (2, 2, "2026-11-11 15:00", "diesel_s10", 100, 6.0, 5000))
    e = erro(conn, A, (2, 2, "2026-11-11 09:00", "diesel_s10", 100, 6.0, 5200))
    assert e is not None and e[0] == 1644 and "odômetro" in e[1].lower()

def test_relatorio_de_consumo_nao_quebra(conn):
    with conn.cursor() as c:
        c.execute("SELECT COUNT(*) n FROM vw_consumo")
        assert c.fetchone()["n"] >= 0


# ---------------------------------------------------------------- edição e exclusão
def test_excluir_viagem_com_multa_atribuida_recusado(conn):
    with conn.cursor() as c:
        c.execute(M, ("SE20", 1, "2026-11-10 10:30", "media", 1, "2026-11-13"))
    e = erro(conn, "DELETE FROM viagem WHERE caminhao_id=1 AND saida='2026-11-10 08:00'")
    assert e is not None and e[0] == 1644 and "multa" in e[1].lower()

def test_excluir_viagem_sem_multa_aceito(conn):
    assert erro(conn, "DELETE FROM viagem WHERE caminhao_id=1 AND saida='2026-11-10 08:00'") is None

def test_excluir_manutencao_aberta_reativa_caminhao(conn):
    with conn.cursor() as c:
        c.execute("INSERT INTO manutencao (caminhao_id,tipo,data_entrada,km_caminhao,descricao,oficina) VALUES (4,'corretiva','2026-11-14',100,'x','y')")
        mid = c.lastrowid
        c.execute("DELETE FROM manutencao WHERE manutencao_id=%s", (mid,))
        c.execute("SELECT status FROM caminhao WHERE caminhao_id=4")
        assert c.fetchone()["status"] == "ativo"

def test_caminhao_ativo_com_manutencao_aberta_recusado(conn):
    with conn.cursor() as c:
        c.execute("INSERT INTO manutencao (caminhao_id,tipo,data_entrada,km_caminhao,descricao,oficina) VALUES (4,'corretiva','2026-11-14',100,'x','y')")
    e = erro(conn, "UPDATE caminhao SET status='ativo' WHERE caminhao_id=4")
    assert e is not None and e[0] == 1644 and "oficina" in e[1].lower()

def test_editar_multa_trocar_condutor_desliga_automatico(conn):
    with conn.cursor() as c:
        c.execute(M, ("SE21", 1, "2026-11-10 10:30", "media", 1, "2026-11-13"))
        c.execute("UPDATE multa SET motorista_id=4 WHERE auto_infracao='SE21'")
        c.execute("SELECT motorista_id, condutor_auto FROM multa WHERE auto_infracao='SE21'")
        r = c.fetchone()
    assert r["motorista_id"] == 4 and r["condutor_auto"] == 0

def test_editar_multa_limpar_condutor_reidentifica(conn):
    with conn.cursor() as c:
        c.execute(M, ("SE22", 1, "2026-11-10 10:30", "media", 1, "2026-11-13"))
        c.execute("UPDATE multa SET motorista_id=4 WHERE auto_infracao='SE22'")
        c.execute("UPDATE multa SET motorista_id=NULL WHERE auto_infracao='SE22'")
        c.execute("SELECT motorista_id, condutor_auto FROM multa WHERE auto_infracao='SE22'")
        r = c.fetchone()
    assert r["motorista_id"] == 1 and r["condutor_auto"] == 1
