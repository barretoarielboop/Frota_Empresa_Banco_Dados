"""
Robô de testes da frota.

executar(intensidade) recria o banco `frota_teste` com dados de exemplo, roda as quatro
etapas e devolve um relatório com nota de 0 a 100. NUNCA conecta ao banco principal:
todas as conexões do robô passam por app.robo.base.conexao_teste().
"""
import random
import time

from app.db import BANCO_TESTE
from app.robo import carga, concorrencia, indices, integridade
from app.robo.base import status

ESCALA = {"leve": 0.15, "medio": 0.4, "pesado": 1.0}   # tamanho do banco de teste
PESOS = {"Integridade": 35, "Concorrência": 25, "Carga": 25, "Consultas e índices": 15}


def executar(intensidade: str = "leve", progresso=None) -> dict:
    if intensidade not in ESCALA:
        raise ValueError("intensidade deve ser leve, medio ou pesado")
    avisa = progresso or (lambda etapa, pct: None)
    rng = random.Random()
    t0 = time.perf_counter()

    avisa("Preparando o banco de teste (frota_teste)", 2)
    from scripts.criar_banco import recriar
    prep = recriar(BANCO_TESTE, com_dados=True, escala=ESCALA[intensidade], verbose=False, salvar_gabarito=False)

    etapas = []
    avisa("Etapa 1/4 — Integridade", 15)
    etapas.append(integridade.executar(rng))
    avisa("Etapa 2/4 — Concorrência", 30)
    etapas.append(concorrencia.executar(intensidade, rng))
    avisa("Etapa 3/4 — Carga", 50)
    etapas.append(carga.executar(intensidade, rng))
    avisa("Etapa 4/4 — Consultas e índices", 90)
    etapas.append(indices.executar(rng))

    nota = round(sum(PESOS[e["nome"]] * e["nota"] for e in etapas) / sum(PESOS.values()))
    rel = {"intensidade": intensidade, "nota": nota, "status": status(nota),
           "duracao_s": round(time.perf_counter() - t0, 1), "banco_testado": BANCO_TESTE,
           "banco_de_teste": {k: prep.get(k) for k in ("caminhoes", "motoristas", "viagens", "abastecimentos", "multas",
                                                        "manutencoes", "segundos")},
           "pesos": PESOS, "etapas": etapas}
    avisa("Concluído", 100)
    return rel
