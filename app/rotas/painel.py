"""Painel de indicadores e relatórios gerenciais (baseados nas visões do banco)."""
from fastapi import APIRouter, Depends, HTTPException

from app.deps import get_conn
from app.rotas.cadastros import consulta

r = APIRouter(prefix="/api")


@r.get("/painel")
def painel(conn=Depends(get_conn)):
    k = consulta(conn, """
      SELECT (SELECT COUNT(*) FROM caminhao WHERE status='ativo')                    AS caminhoes_ativos,
             (SELECT COUNT(*) FROM caminhao WHERE status='em_manutencao')            AS caminhoes_em_manutencao,
             (SELECT COUNT(*) FROM viagem WHERE chegada IS NULL)                     AS viagens_em_andamento,
             (SELECT COUNT(*) FROM motorista WHERE ativo)                            AS motoristas_ativos,
             (SELECT COUNT(*) FROM motorista WHERE ativo AND cnh_validade < CURRENT_DATE + INTERVAL 60 DAY) AS cnh_vencendo,
             (SELECT COUNT(*) FROM multa WHERE situacao='aberta')                    AS multas_abertas,
             (SELECT COUNT(*) FROM multa WHERE situacao='aberta' AND motorista_id IS NULL) AS multas_sem_condutor,
             (SELECT COUNT(*) FROM multa WHERE situacao='aberta' AND prazo_indicacao <= CURRENT_DATE + INTERVAL 7 DAY) AS multas_prazo_7_dias,
             (SELECT COUNT(*) FROM vw_revisao_pendente)                              AS revisoes_vencidas,
             (SELECT COUNT(*) FROM vw_consumo WHERE alerta='INVESTIGAR')             AS alertas_consumo,
             (SELECT ROUND(SUM(valor_total),2) FROM abastecimento WHERE data_hora >= CURRENT_DATE - INTERVAL 30 DAY) AS gasto_combustivel_30d,
             (SELECT SUM(km_chegada-km_saida) FROM viagem WHERE saida >= CURRENT_DATE - INTERVAL 30 DAY AND km_chegada IS NOT NULL) AS km_30d
    """)[0]
    k["identificacao_multas"] = consulta(conn, """SELECT COUNT(*) total, SUM(condutor_auto) identificadas,
                                                         SUM(motorista_id IS NULL) sem_condutor FROM multa""")[0]
    return k


RELATORIOS = {
    "consumo": "SELECT * FROM vw_consumo ORDER BY variacao_pct",
    "revisoes": "SELECT * FROM vw_revisao_pendente ORDER BY km_em_atraso DESC",
    "custo-km": "SELECT * FROM vw_custo_km WHERE km_rodados > 0 ORDER BY custo_por_km DESC",
    "multas-abertas": "SELECT * FROM vw_multas_abertas ORDER BY prazo_indicacao",
    "ranking-pontos": """SELECT mo.nome, mo.cnh_categoria, COUNT(*) multas, SUM(mu.pontos) pontos, SUM(mu.valor) valor
                           FROM multa mu JOIN motorista mo ON mo.motorista_id = mu.motorista_id
                          WHERE mu.data_hora_infracao >= CURRENT_DATE - INTERVAL 12 MONTH
                          GROUP BY mo.motorista_id, mo.nome, mo.cnh_categoria ORDER BY pontos DESC LIMIT 15""",
}


@r.get("/relatorios/{nome}")
def relatorio(nome: str, conn=Depends(get_conn)):
    if nome not in RELATORIOS:
        raise HTTPException(404, detail="Relatório inexistente")
    return consulta(conn, RELATORIOS[nome])
