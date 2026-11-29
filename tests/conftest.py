import sys
from pathlib import Path

import pymysql
import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from app.db import conectar  # noqa: E402
from scripts.criar_banco import recriar  # noqa: E402

BANCO_PYTEST = "frota_pytest"


@pytest.fixture(scope="session")
def banco():
    """Banco só com a estrutura + um cenário mínimo, recriado uma vez por sessão de testes."""
    recriar(BANCO_PYTEST, com_dados=False, verbose=False)
    conn = conectar(BANCO_PYTEST, autocommit=True)
    with conn.cursor() as c:
        c.execute("""INSERT INTO caminhao (placa,renavam,marca,modelo,ano,tipo,capacidade_tanque_l,carga_max_kg,
                     categoria_cnh_exigida,data_aquisicao) VALUES
                     ('TST1A11','90000000001','Volvo','FH 540',2022,'cavalo_mecanico',600,48000,'E','2024-01-10'),
                     ('TST2B22','90000000002','Mercedes-Benz','Atego 2426',2021,'truck',300,14000,'C','2024-01-10'),
                     ('TST3C33','90000000003','Scania','R 450',2022,'cavalo_mecanico',700,48000,'E','2024-01-10'),
                     ('TST4D44','90000000004','VW','Constellation 24.280',2020,'truck',275,14000,'C','2024-01-10')""")
        c.execute("""INSERT INTO motorista (nome,cpf,cnh_numero,cnh_categoria,cnh_validade,data_admissao) VALUES
                     ('José Ribeiro','94580730224','80000000001','E','2029-05-01','2020-01-01'),
                     ('Márcia Andrade','03642621252','80000000002','C','2029-05-01','2020-01-01'),
                     ('Antônio Vencido','15736819384','80000000003','E','2026-10-01','2020-01-01'),
                     ('Carlos Lima','99722003372','80000000004','E','2029-05-01','2020-01-01')""")
        # viagem base: TST1A11 com José em 10/11/2026 08:00-12:00, km 1000→1300
        c.execute("""INSERT INTO viagem (caminhao_id,motorista_id,saida,chegada,km_saida,km_chegada,origem,destino,carga_kg)
                     VALUES (1,1,'2026-11-10 08:00','2026-11-10 12:00',1000,1300,'Aracaju','Salvador',30000)""")
    conn.close()
    return BANCO_PYTEST


@pytest.fixture
def conn(banco):
    """Conexão em transação desfeita ao fim de cada teste (não deixa lixo)."""
    c = conectar(banco)
    yield c
    c.rollback()
    c.close()


def erro(conn, sql, args=None):
    """Executa sql e devolve (codigo, mensagem) do erro MySQL, ou None se não houve erro."""
    try:
        with conn.cursor() as cur:
            cur.execute(sql, args)
        return None
    except pymysql.MySQLError as e:
        return e.args[0], str(e.args[1])


def um(conn, sql, args=None):
    with conn.cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchone()
