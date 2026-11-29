"""Cadastros e listagens: caminhões, motoristas, viagens, abastecimentos, multas e manutenções."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException

from app.deps import get_conn
from app.modelos import (AbastecimentoIn, CaminhaoIn, CaminhaoUpd, EncerrarManutencaoIn, EncerrarViagemIn, ManutencaoIn,
                         MotoristaIn, MotoristaUpd, MultaIn, MultaUpd, SituacaoMultaIn, ViagemIn)

r = APIRouter(prefix="/api")


def consulta(conn, sql, args=None):
    with conn.cursor() as c:
        c.execute(sql, args)
        return c.fetchall()


def inserir(conn, tabela: str, dados: dict) -> int:
    cols = ", ".join(dados)
    marcas = ", ".join(["%s"] * len(dados))
    with conn.cursor() as c:
        c.execute(f"INSERT INTO {tabela} ({cols}) VALUES ({marcas})", list(dados.values()))
        novo = c.lastrowid
    conn.commit()
    return novo


def atualizar(conn, tabela: str, chave: str, ident: int, dados: dict) -> None:
    """UPDATE de todos os campos enviados; 404 se o registro não existe. As regras do banco (CHECK, gatilhos)
    valem igual à criação."""
    with conn.cursor() as c:
        if not c.execute(f"SELECT 1 FROM {tabela} WHERE {chave}=%s", (ident,)):
            raise HTTPException(404, detail="Registro não encontrado")
        sets = ", ".join(f"{k}=%s" for k in dados)
        c.execute(f"UPDATE {tabela} SET {sets} WHERE {chave}=%s", list(dados.values()) + [ident])
    conn.commit()


def excluir(conn, tabela: str, chave: str, ident: int) -> dict:
    with conn.cursor() as c:
        if not c.execute(f"DELETE FROM {tabela} WHERE {chave}=%s", (ident,)):
            raise HTTPException(404, detail="Registro não encontrado")
    conn.commit()
    return {"mensagem": "Registro excluído", "id": ident}


def um_ou_404(linhas, oque="registro"):
    if not linhas:
        raise HTTPException(404, detail=f"{oque} não encontrado")
    return linhas[0]


# ------------------------------------------------------------------ caminhões
SQL_CAMINHOES = """SELECT c.*, k.km_atual FROM caminhao c JOIN vw_km_atual k ON k.caminhao_id = c.caminhao_id"""

@r.get("/caminhoes")
def listar_caminhoes(conn=Depends(get_conn)):
    return consulta(conn, SQL_CAMINHOES + " ORDER BY c.placa")

@r.post("/caminhoes", status_code=201)
def criar_caminhao(d: CaminhaoIn, conn=Depends(get_conn)):
    i = inserir(conn, "caminhao", d.model_dump())
    return um_ou_404(consulta(conn, SQL_CAMINHOES + " WHERE c.caminhao_id=%s", (i,)))

@r.put("/caminhoes/{caminhao_id}")
def editar_caminhao(caminhao_id: int, d: CaminhaoUpd, conn=Depends(get_conn)):
    atualizar(conn, "caminhao", "caminhao_id", caminhao_id, d.model_dump())
    return um_ou_404(consulta(conn, SQL_CAMINHOES + " WHERE c.caminhao_id=%s", (caminhao_id,)))

@r.delete("/caminhoes/{caminhao_id}")
def excluir_caminhao(caminhao_id: int, conn=Depends(get_conn)):
    return excluir(conn, "caminhao", "caminhao_id", caminhao_id)


# ------------------------------------------------------------------ motoristas
@r.get("/motoristas")
def listar_motoristas(conn=Depends(get_conn)):
    return consulta(conn, """SELECT m.*, DATEDIFF(m.cnh_validade, CURRENT_DATE) AS dias_para_vencer_cnh
                               FROM motorista m ORDER BY m.nome""")

@r.post("/motoristas", status_code=201)
def criar_motorista(d: MotoristaIn, conn=Depends(get_conn)):
    i = inserir(conn, "motorista", d.model_dump())
    return um_ou_404(consulta(conn, "SELECT * FROM motorista WHERE motorista_id=%s", (i,)))

@r.put("/motoristas/{motorista_id}")
def editar_motorista(motorista_id: int, d: MotoristaUpd, conn=Depends(get_conn)):
    atualizar(conn, "motorista", "motorista_id", motorista_id, d.model_dump())
    return um_ou_404(consulta(conn, "SELECT * FROM motorista WHERE motorista_id=%s", (motorista_id,)))

@r.delete("/motoristas/{motorista_id}")
def excluir_motorista(motorista_id: int, conn=Depends(get_conn)):
    return excluir(conn, "motorista", "motorista_id", motorista_id)


# ------------------------------------------------------------------ viagens
SQL_VIAGENS = """SELECT v.viagem_id, v.caminhao_id, c.placa, v.motorista_id, m.nome AS motorista, v.saida, v.chegada,
                        v.km_saida, v.km_chegada, v.origem, v.destino, v.carga_kg, v.descricao_carga
                   FROM viagem v JOIN caminhao c ON c.caminhao_id = v.caminhao_id
                   JOIN motorista m ON m.motorista_id = v.motorista_id"""

@r.get("/viagens")
def listar_viagens(caminhao_id: Optional[int] = None, em_andamento: bool = False, limite: int = 100,
                   conn=Depends(get_conn)):
    filtros, args = [], []
    if caminhao_id:
        filtros.append("v.caminhao_id = %s"); args.append(caminhao_id)
    if em_andamento:
        filtros.append("v.chegada IS NULL")
    where = (" WHERE " + " AND ".join(filtros)) if filtros else ""
    return consulta(conn, SQL_VIAGENS + where + " ORDER BY v.saida DESC LIMIT %s", args + [min(limite, 1000)])

@r.post("/viagens", status_code=201)
def criar_viagem(d: ViagemIn, conn=Depends(get_conn)):
    i = inserir(conn, "viagem", d.model_dump())
    return um_ou_404(consulta(conn, SQL_VIAGENS + " WHERE v.viagem_id=%s", (i,)))

@r.put("/viagens/{viagem_id}")
def editar_viagem(viagem_id: int, d: ViagemIn, conn=Depends(get_conn)):
    atualizar(conn, "viagem", "viagem_id", viagem_id, d.model_dump())
    return um_ou_404(consulta(conn, SQL_VIAGENS + " WHERE v.viagem_id=%s", (viagem_id,)))

@r.delete("/viagens/{viagem_id}")
def excluir_viagem(viagem_id: int, conn=Depends(get_conn)):
    return excluir(conn, "viagem", "viagem_id", viagem_id)

@r.patch("/viagens/{viagem_id}/encerrar")
def encerrar_viagem(viagem_id: int, d: EncerrarViagemIn, conn=Depends(get_conn)):
    with conn.cursor() as c:
        n = c.execute("UPDATE viagem SET chegada=%s, km_chegada=%s WHERE viagem_id=%s AND chegada IS NULL",
                      (d.chegada, d.km_chegada, viagem_id))
    conn.commit()
    if not n:
        raise HTTPException(404, detail="Viagem não encontrada ou já encerrada")
    return um_ou_404(consulta(conn, SQL_VIAGENS + " WHERE v.viagem_id=%s", (viagem_id,)))


# ------------------------------------------------------------------ abastecimentos
SQL_ABAST = """SELECT a.*, c.placa, m.nome AS motorista FROM abastecimento a
                 JOIN caminhao c ON c.caminhao_id = a.caminhao_id JOIN motorista m ON m.motorista_id = a.motorista_id"""

@r.get("/abastecimentos")
def listar_abastecimentos(caminhao_id: Optional[int] = None, limite: int = 100, conn=Depends(get_conn)):
    where, args = (" WHERE a.caminhao_id=%s", [caminhao_id]) if caminhao_id else ("", [])
    return consulta(conn, SQL_ABAST + where + " ORDER BY a.data_hora DESC LIMIT %s", args + [min(limite, 1000)])

@r.post("/abastecimentos", status_code=201)
def criar_abastecimento(d: AbastecimentoIn, conn=Depends(get_conn)):
    i = inserir(conn, "abastecimento", d.model_dump())
    return um_ou_404(consulta(conn, SQL_ABAST + " WHERE a.abastecimento_id=%s", (i,)))

@r.put("/abastecimentos/{abastecimento_id}")
def editar_abastecimento(abastecimento_id: int, d: AbastecimentoIn, conn=Depends(get_conn)):
    atualizar(conn, "abastecimento", "abastecimento_id", abastecimento_id, d.model_dump())
    return um_ou_404(consulta(conn, SQL_ABAST + " WHERE a.abastecimento_id=%s", (abastecimento_id,)))

@r.delete("/abastecimentos/{abastecimento_id}")
def excluir_abastecimento(abastecimento_id: int, conn=Depends(get_conn)):
    return excluir(conn, "abastecimento", "abastecimento_id", abastecimento_id)


# ------------------------------------------------------------------ multas
SQL_MULTAS = """SELECT mu.*, c.placa, mo.nome AS condutor FROM multa mu
                  JOIN caminhao c ON c.caminhao_id = mu.caminhao_id
                  LEFT JOIN motorista mo ON mo.motorista_id = mu.motorista_id"""

@r.get("/multas")
def listar_multas(situacao: Optional[str] = None, limite: int = 200, conn=Depends(get_conn)):
    where, args = (" WHERE mu.situacao=%s", [situacao]) if situacao else ("", [])
    return consulta(conn, SQL_MULTAS + where + " ORDER BY mu.data_hora_infracao DESC LIMIT %s", args + [min(limite, 1000)])

@r.post("/multas", status_code=201)
def criar_multa(d: MultaIn, conn=Depends(get_conn)):
    dados = d.model_dump()
    if dados["motorista_id"] is None:
        dados.pop("motorista_id")
    i = inserir(conn, "multa", dados)
    return um_ou_404(consulta(conn, SQL_MULTAS + " WHERE mu.multa_id=%s", (i,)))

@r.put("/multas/{multa_id}")
def editar_multa(multa_id: int, d: MultaUpd, conn=Depends(get_conn)):
    # motorista vazio → o banco identifica o condutor de novo pela viagem
    atualizar(conn, "multa", "multa_id", multa_id, d.model_dump())
    return um_ou_404(consulta(conn, SQL_MULTAS + " WHERE mu.multa_id=%s", (multa_id,)))

@r.delete("/multas/{multa_id}")
def excluir_multa(multa_id: int, conn=Depends(get_conn)):
    return excluir(conn, "multa", "multa_id", multa_id)

@r.patch("/multas/{multa_id}/situacao")
def mudar_situacao_multa(multa_id: int, d: SituacaoMultaIn, conn=Depends(get_conn)):
    with conn.cursor() as c:
        n = c.execute("UPDATE multa SET situacao=%s WHERE multa_id=%s", (d.situacao, multa_id))
    conn.commit()
    return um_ou_404(consulta(conn, SQL_MULTAS + " WHERE mu.multa_id=%s", (multa_id,)), "Multa")


# ------------------------------------------------------------------ manutenções
SQL_MANUT = """SELECT mn.*, c.placa FROM manutencao mn JOIN caminhao c ON c.caminhao_id = mn.caminhao_id"""

@r.get("/manutencoes")
def listar_manutencoes(caminhao_id: Optional[int] = None, limite: int = 100, conn=Depends(get_conn)):
    where, args = (" WHERE mn.caminhao_id=%s", [caminhao_id]) if caminhao_id else ("", [])
    return consulta(conn, SQL_MANUT + where + " ORDER BY (mn.data_saida IS NULL) DESC, mn.data_entrada DESC LIMIT %s",
                    args + [min(limite, 1000)])

@r.post("/manutencoes", status_code=201)
def criar_manutencao(d: ManutencaoIn, conn=Depends(get_conn)):
    i = inserir(conn, "manutencao", d.model_dump())
    return um_ou_404(consulta(conn, SQL_MANUT + " WHERE mn.manutencao_id=%s", (i,)))

@r.put("/manutencoes/{manutencao_id}")
def editar_manutencao(manutencao_id: int, d: ManutencaoIn, conn=Depends(get_conn)):
    atualizar(conn, "manutencao", "manutencao_id", manutencao_id, d.model_dump())
    return um_ou_404(consulta(conn, SQL_MANUT + " WHERE mn.manutencao_id=%s", (manutencao_id,)))

@r.delete("/manutencoes/{manutencao_id}")
def excluir_manutencao(manutencao_id: int, conn=Depends(get_conn)):
    return excluir(conn, "manutencao", "manutencao_id", manutencao_id)

@r.patch("/manutencoes/{manutencao_id}/encerrar")
def encerrar_manutencao(manutencao_id: int, d: EncerrarManutencaoIn, conn=Depends(get_conn)):
    with conn.cursor() as c:
        n = c.execute("UPDATE manutencao SET data_saida=%s, custo=%s WHERE manutencao_id=%s AND data_saida IS NULL",
                      (d.data_saida, d.custo, manutencao_id))
    conn.commit()
    if not n:
        raise HTTPException(404, detail="Manutenção não encontrada ou já encerrada")
    return um_ou_404(consulta(conn, SQL_MANUT + " WHERE mn.manutencao_id=%s", (manutencao_id,)))
