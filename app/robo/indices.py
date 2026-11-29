"""
Etapa 4 — Consultas e índices: para cada consulta crítica, confere no EXPLAIN se o MySQL
usa o índice esperado e mede o tempo com e sem ele (IGNORE INDEX).
"""
import json
import random
import statistics
import time

from app.robo.base import conexao_teste, status

REPETICOES = 15
LIMITE_MS = 20.0
PEQUENA = 1000          # linhas


def _consultas(conn, rng):
    with conn.cursor() as c:
        c.execute("SELECT caminhao_id, saida FROM viagem WHERE chegada IS NOT NULL ORDER BY RAND(%s) LIMIT 1", (rng.randint(1, 10**6),))
        v = c.fetchone()
        c.execute("SELECT motorista_id FROM multa WHERE motorista_id IS NOT NULL GROUP BY motorista_id ORDER BY COUNT(*) DESC LIMIT 1")
        m = c.fetchone() or {"motorista_id": 1}
        c.execute("SELECT MAX(data_hora) dh FROM abastecimento")
        dh = c.fetchone()["dh"]
    cam, inst = v["caminhao_id"], v["saida"]
    return [
        ("Identificar o condutor de uma multa (caminhão + instante)", "viagem", "idx_viagem_cam_periodo",
         "SELECT u.motorista_id FROM (SELECT motorista_id, fim FROM viagem {h} WHERE caminhao_id=%s AND saida <= %s "
         "ORDER BY saida DESC LIMIT 1) u WHERE u.fim > %s", (cam, inst, inst)),
        ("Conferir a agenda do caminhão (usada pelo gatilho)", "viagem", "idx_viagem_cam_periodo",
         "SELECT fim FROM viagem {h} WHERE caminhao_id=%s AND saida < %s ORDER BY saida DESC LIMIT 1", (cam, inst)),
        ("Abastecimentos de um caminhão nos últimos 90 dias", "abastecimento", "idx_abast_cobertura",
         "SELECT SUM(litros), COUNT(*) FROM abastecimento {h} WHERE caminhao_id=%s AND data_hora >= %s - INTERVAL 90 DAY",
         (cam, dh)),
        ("Fila de multas abertas que vencem em 7 dias", "multa", "idx_multa_sit_prazo",
         "SELECT auto_infracao, prazo_indicacao FROM multa {h} WHERE situacao='aberta' "
         "AND prazo_indicacao <= CURRENT_DATE + INTERVAL 7 DAY", ()),
        ("Histórico de multas de um motorista", "multa", "idx_multa_mot_data",
         "SELECT COUNT(*), SUM(pontos) FROM multa {h} WHERE motorista_id=%s AND data_hora_infracao >= %s - INTERVAL 12 MONTH",
         (m["motorista_id"], dh)),
    ]


def _indices_usados(plano):
    usados = []
    def anda(no):
        if isinstance(no, dict):
            if "key" in no:
                usados.append(no["key"])
            for v in no.values():
                anda(v)
        elif isinstance(no, list):
            for v in no:
                anda(v)
    anda(plano)
    return usados


def _mede(conn, sql, args):
    """Mediana do tempo (ms) e número de linhas devolvidas."""
    tempos, n = [], 0
    with conn.cursor() as c:
        for i in range(REPETICOES + 2):
            t0 = time.perf_counter()
            c.execute(sql, args)
            n = len(c.fetchall())
            if i >= 2:                       # 2 execuções de aquecimento
                tempos.append((time.perf_counter() - t0) * 1000)
    return round(statistics.median(tempos), 3), n


def executar(rng: random.Random) -> dict:
    conn = conexao_teste(autocommit=True)
    det = []
    try:
        for nome, tabela, indice, sql, args in _consultas(conn, rng):
            com = sql.format(h="")
            sem = sql.format(h=f"IGNORE INDEX ({indice})")
            with conn.cursor() as c:
                c.execute("EXPLAIN FORMAT=JSON " + com, args)
                plano = json.loads(list(c.fetchone().values())[0])
                c.execute("EXPLAIN FORMAT=JSON " + sem, args)
                plano_sem = json.loads(list(c.fetchone().values())[0])
            usados = _indices_usados(plano)
            (t_com, n_res), (t_sem, _) = _mede(conn, com, args), _mede(conn, sem, args)
            with conn.cursor() as c:
                c.execute(f"SELECT COUNT(*) n FROM {tabela}")
                linhas = c.fetchone()["n"]
            # Em tabela pequena o otimizador pode preferir ler tudo: é a escolha certa, não um defeito.
            pequena = linhas < PEQUENA
            # Se a consulta devolve boa parte da tabela, ler tudo também é a escolha certa.
            pouco_seletiva = linhas > 0 and n_res / linhas > 0.2
            det.append({"consulta": nome, "indice_esperado": indice, "indices_usados": usados,
                        "indices_sem_hint": _indices_usados(plano_sem), "ms_com_indice": t_com, "ms_sem_indice": t_sem,
                        "ganho_x": round(t_sem / t_com, 1) if t_com else None, "linhas_tabela": linhas,
                        "linhas_resultado": n_res,
                        "observacao": ("" if indice in usados else
                                       "tabela pequena: o otimizador preferiu ler a tabela inteira" if pequena else
                                       f"consulta pouco seletiva ({100 * n_res / linhas:.0f}% da tabela): ler tudo é mais barato"
                                       if pouco_seletiva else "ÍNDICE NÃO USADO"),
                        "passou": (indice in usados or pequena or pouco_seletiva) and t_com <= LIMITE_MS})
    finally:
        conn.close()
    ok = sum(d["passou"] for d in det)
    nota = round(100 * ok / len(det))
    return {"nome": "Consultas e índices", "nota": nota, "status": status(nota),
            "resumo": {"consultas": len(det), "aprovadas": ok, "limite_ms": LIMITE_MS}, "detalhes": det}
