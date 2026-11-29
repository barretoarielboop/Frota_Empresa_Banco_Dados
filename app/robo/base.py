"""Peças comuns do robô: registro de casos, estatística e cálculo de status."""
import random
import statistics

import pymysql

from app.db import BANCO_TESTE, conectar


def status(nota: float) -> str:
    return "verde" if nota >= 90 else ("amarelo" if nota >= 70 else "vermelho")


def percentil(valores, p):
    if not valores:
        return 0.0
    v = sorted(valores)
    k = (len(v) - 1) * p / 100
    i = int(k)
    return round(v[i] + (v[min(i + 1, len(v) - 1)] - v[i]) * (k - i), 2)


def resumo_latencia(ms):
    return {"n": len(ms), "media_ms": round(statistics.mean(ms), 2) if ms else 0,
            "p50_ms": percentil(ms, 50), "p95_ms": percentil(ms, 95), "p99_ms": percentil(ms, 99),
            "max_ms": round(max(ms), 2) if ms else 0}


class Verificador:
    """Guarda cada caso com o resultado esperado e o obtido."""

    def __init__(self):
        self.casos = []

    def registra(self, categoria, descricao, esperado, obtido, mensagem=""):
        tipo_e, valor_e = esperado
        tipo_o, valor_o = obtido
        if tipo_e == "erro":
            passou = tipo_o == "erro" and valor_o == valor_e
        else:
            passou = tipo_o == "ok" and (valor_e is None or str(valor_o) == str(valor_e))
        self.casos.append({"categoria": categoria, "descricao": descricao,
                           "esperado": f"erro {valor_e}" if tipo_e == "erro" else f"aceito{'' if valor_e is None else ' = ' + str(valor_e)}",
                           "obtido": f"erro {valor_o}" if tipo_o == "erro" else f"aceito{'' if valor_o is None else ' = ' + str(valor_o)}",
                           "mensagem": mensagem, "passou": passou})
        return passou


def conexao_teste(autocommit=False):
    """Única forma de o robô abrir conexão: sempre no banco frota_teste."""
    return conectar(BANCO_TESTE, autocommit=autocommit)


def cpf_valido(rng: random.Random) -> str:
    while True:
        n = [rng.randint(0, 9) for _ in range(9)]
        if len(set(n)) > 1:
            break
    for k in (10, 11):
        s = sum(d * w for d, w in zip(n, range(k, 1, -1)))
        dv = (s * 10) % 11
        n.append(0 if dv == 10 else dv)
    return "".join(map(str, n))


def codigo_erro(e: Exception):
    return e.args[0] if isinstance(e, pymysql.MySQLError) and e.args else type(e).__name__
