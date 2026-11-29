"""
Etapa 3 — Carga (estresse): K usuários virtuais por T segundos fazendo operações reais
misturadas. Mede vazão e latência, separa recusas esperadas (regra do banco) de erros
inesperados e, ao final, confere se ALGUMA regra foi violada nos dados gravados.
"""
import random
import threading
import time
import uuid
from collections import defaultdict

from app.robo.base import codigo_erro, conexao_teste, resumo_latencia, status

PARAMS = {"leve": (8, 10), "medio": (20, 20), "pesado": (40, 30)}   # usuários, segundos
PESOS = {"painel": 20, "registrar_viagem": 25, "abastecer": 15, "lancar_multa": 10,
         "identificar_condutor": 15, "relatorio_consumo": 5, "agenda_caminhao": 10}

SQL_PAINEL = """SELECT (SELECT COUNT(*) FROM caminhao WHERE status='ativo') a,
                       (SELECT COUNT(*) FROM viagem WHERE chegada IS NULL) b,
                       (SELECT COUNT(*) FROM multa WHERE situacao='aberta') c,
                       (SELECT COUNT(*) FROM multa WHERE situacao='aberta' AND prazo_indicacao <= CURRENT_DATE + INTERVAL 7 DAY) d"""

INVARIANTES = {
    "Caminhão em viagens sobrepostas": """SELECT COUNT(*) n FROM (SELECT saida, LAG(fim) OVER (PARTITION BY caminhao_id ORDER BY saida) pf
                                            FROM viagem) x WHERE pf > saida""",
    "Motorista em viagens sobrepostas": """SELECT COUNT(*) n FROM (SELECT saida, LAG(fim) OVER (PARTITION BY motorista_id ORDER BY saida) pf
                                             FROM viagem) x WHERE pf > saida""",
    "Odômetro regressivo entre viagens": """SELECT COUNT(*) n FROM (SELECT km_saida, LAG(km_chegada) OVER (PARTITION BY caminhao_id ORDER BY saida) pk
                                              FROM viagem) x WHERE pk > km_saida""",
    "Odômetro regressivo nos abastecimentos": """SELECT COUNT(*) n FROM (SELECT km_odometro, LAG(km_odometro) OVER
                                                   (PARTITION BY caminhao_id ORDER BY data_hora) pk FROM abastecimento) x
                                                  WHERE pk > km_odometro""",
    "Abastecimento maior que o tanque": """SELECT COUNT(*) n FROM abastecimento a JOIN caminhao c USING (caminhao_id)
                                             WHERE a.combustivel <> 'arla32' AND a.litros > c.capacidade_tanque_l""",
    "Carga acima da capacidade": """SELECT COUNT(*) n FROM viagem v JOIN caminhao c USING (caminhao_id) WHERE v.carga_kg > c.carga_max_kg""",
    "Viagem com CNH vencida": """SELECT COUNT(*) n FROM viagem v JOIN motorista m USING (motorista_id) WHERE m.cnh_validade < DATE(v.saida)""",
    "CNH de categoria insuficiente": """SELECT COUNT(*) n FROM viagem v JOIN motorista m USING (motorista_id) JOIN caminhao c USING (caminhao_id)
                                          WHERE m.cnh_categoria + 0 < c.categoria_cnh_exigida + 0""",
    "Multa atribuída ao condutor errado": """SELECT COUNT(*) n FROM multa mu WHERE mu.condutor_auto AND NOT EXISTS
                                               (SELECT 1 FROM viagem v WHERE v.caminhao_id = mu.caminhao_id AND v.motorista_id = mu.motorista_id
                                                  AND v.saida <= mu.data_hora_infracao AND v.fim > mu.data_hora_infracao)""",
}


class Usuario(threading.Thread):
    def __init__(self, uid, prazo, catalogo, rng_seed, saida):
        super().__init__(daemon=True)
        self.uid, self.prazo, self.cat, self.saida = uid, prazo, catalogo, saida
        self.rng = random.Random(rng_seed)

    def run(self):
        conn = conexao_teste()
        ops, pesos = list(PESOS), list(PESOS.values())
        try:
            while time.perf_counter() < self.prazo:
                op = self.rng.choices(ops, weights=pesos)[0]
                t0 = time.perf_counter()
                try:
                    getattr(self, op)(conn)
                    conn.commit()
                    res = "ok"
                except Exception as e:      # noqa: BLE001
                    conn.rollback()
                    res = codigo_erro(e)
                self.saida.append((op, res, (time.perf_counter() - t0) * 1000))
        finally:
            conn.close()

    # ---------------------------------------------------------------- operações
    def painel(self, conn):
        with conn.cursor() as c:
            c.execute(SQL_PAINEL)
            c.fetchall()

    def _caminhao(self):
        return self.rng.choice(self.cat["caminhoes"])

    def registrar_viagem(self, conn):
        cam = self._caminhao()
        with conn.cursor() as c:
            c.execute("SELECT fim, km_chegada, km_saida FROM viagem WHERE caminhao_id=%s ORDER BY saida DESC LIMIT 1",
                      (cam["caminhao_id"],))
            u = c.fetchone()
            ini = (u["fim"] if u else self.cat["inicio"])
            if ini.year > 9000:            # viagem em andamento: tenta mesmo assim (será recusada)
                ini = self.cat["inicio"]
            saida = ini + _min(self.rng.randint(20, 240))
            km = (u["km_chegada"] or u["km_saida"]) if u else 0
            dist = self.rng.randint(50, 600)
            mot = self.rng.choice([m for m in self.cat["motoristas"] if m["cat"] >= cam["cat"]])
            c.execute("INSERT INTO viagem (caminhao_id,motorista_id,saida,chegada,km_saida,km_chegada,origem,destino,carga_kg) "
                      "VALUES (%s,%s,%s,%s,%s,%s,'Aracaju','Destino robô',%s)",
                      (cam["caminhao_id"], mot["motorista_id"], saida, saida + _min(dist), km, km + dist,
                       self.rng.randint(0, cam["carga_max_kg"])))

    def abastecer(self, conn):
        cam = self._caminhao()
        with conn.cursor() as c:
            # último abastecimento e última viagem do caminhão (uma busca no índice cada)
            c.execute("""SELECT GREATEST(COALESCE((SELECT km_odometro FROM abastecimento WHERE caminhao_id=%s
                                                    ORDER BY data_hora DESC LIMIT 1), 0),
                                         COALESCE((SELECT COALESCE(km_chegada, km_saida) FROM viagem WHERE caminhao_id=%s
                                                    ORDER BY saida DESC LIMIT 1), 0)) km,
                                (SELECT data_hora FROM abastecimento WHERE caminhao_id=%s ORDER BY data_hora DESC LIMIT 1) dh""",
                      (cam["caminhao_id"],) * 3)
            u = c.fetchone()
            dh = (u["dh"] or self.cat["inicio"]) + _min(self.rng.randint(30, 600))
            mot = self.rng.choice(self.cat["motoristas"])
            c.execute("INSERT INTO abastecimento (caminhao_id,motorista_id,data_hora,combustivel,litros,preco_litro,km_odometro,posto) "
                      "VALUES (%s,%s,%s,'diesel_s10',%s,6.2,%s,'Posto robô')",
                      (cam["caminhao_id"], mot["motorista_id"], dh,
                       round(self.rng.uniform(50, float(cam["capacidade_tanque_l"]) * 1.05), 2), u["km"]))

    def lancar_multa(self, conn):
        cam = self._caminhao()
        inst = self.cat["inicio_dados"] + _min(self.rng.randint(0, self.cat["minutos_dados"]))
        with conn.cursor() as c:
            c.execute("INSERT INTO multa (auto_infracao,caminhao_id,data_hora_infracao,enquadramento,descricao,gravidade,"
                      "data_notificacao) VALUES (%s,%s,%s,'CTB art. 218, I','carga robô','media',%s)",
                      ("RB" + uuid.uuid4().hex[:16], cam["caminhao_id"], inst, inst.date() + _dias(15)))

    def identificar_condutor(self, conn):
        cam = self._caminhao()
        inst = self.cat["inicio_dados"] + _min(self.rng.randint(0, self.cat["minutos_dados"]))
        with conn.cursor() as c:
            c.execute("""SELECT u.motorista_id FROM (SELECT motorista_id, fim FROM viagem WHERE caminhao_id=%s AND saida <= %s
                          ORDER BY saida DESC LIMIT 1) u WHERE u.fim > %s""", (cam["caminhao_id"], inst, inst))
            c.fetchall()

    def relatorio_consumo(self, conn):
        with conn.cursor() as c:
            c.execute("SELECT * FROM vw_consumo")
            c.fetchall()

    def agenda_caminhao(self, conn):
        with conn.cursor() as c:
            c.execute("SELECT * FROM viagem WHERE caminhao_id=%s ORDER BY saida DESC LIMIT 50", (self._caminhao()["caminhao_id"],))
            c.fetchall()


def _min(m):
    from datetime import timedelta
    return timedelta(minutes=m)


def _dias(d):
    from datetime import timedelta
    return timedelta(days=d)


def _catalogo():
    c = conexao_teste()
    with c.cursor() as cur:
        cur.execute("SELECT caminhao_id, categoria_cnh_exigida+0 cat, carga_max_kg, capacidade_tanque_l FROM caminhao "
                    "WHERE status='ativo' AND placa NOT LIKE 'RB%%'")
        cams = cur.fetchall()
        cur.execute("SELECT motorista_id, cnh_categoria+0 cat FROM motorista WHERE ativo AND nome NOT LIKE '%%Robô%%' "
                    "AND cnh_validade > '2027-06-01'")
        mots = cur.fetchall()
        cur.execute("SELECT MIN(saida) ini, MAX(fim) fim_max, MAX(chegada) ult FROM viagem WHERE caminhao_id IN "
                    "(SELECT caminhao_id FROM caminhao WHERE placa NOT LIKE 'RB%%')")
        p = cur.fetchone()
    c.close()
    return {"caminhoes": cams, "motoristas": mots, "inicio": p["ult"], "inicio_dados": p["ini"],
            "minutos_dados": int((p["ult"] - p["ini"]).total_seconds() // 60)}


def executar(intensidade: str, rng: random.Random) -> dict:
    usuarios, segundos = PARAMS[intensidade]
    cat = _catalogo()
    saida = []
    prazo = time.perf_counter() + segundos
    t0 = time.perf_counter()
    us = [Usuario(k, prazo, cat, rng.randint(0, 10**9), saida) for k in range(usuarios)]
    for u in us:
        u.start()
    for u in us:
        u.join()
    duracao = time.perf_counter() - t0

    por_op = defaultdict(list)
    cont = defaultdict(lambda: defaultdict(int))
    for op, res, ms in saida:
        por_op[op].append(ms)
        cont[op][str(res)] += 1
    todos = [ms for _, _, ms in saida]
    recusas = sum(1 for _, r, _ in saida if r == 1644)
    inesperados = [r for _, r, _ in saida if r not in ("ok", 1644)]

    c = conexao_teste()
    viol = {}
    with c.cursor() as cur:
        for nome, sql in INVARIANTES.items():
            cur.execute(sql)
            viol[nome] = cur.fetchone()["n"]
    c.close()

    total_viol = sum(viol.values())
    taxa_inesp = 100 * len(inesperados) / max(1, len(saida))
    p95 = resumo_latencia(todos)["p95_ms"]
    nota = 0 if total_viol else max(0, round(100 - 10 * taxa_inesp - (30 if p95 > 1000 else 15 if p95 > 500 else 0)))
    detalhes = [{"operacao": op, **resumo_latencia(ms), "resultados": dict(cont[op])} for op, ms in sorted(por_op.items())]
    detalhes += [{"invariante": k, "violacoes": v, "passou": v == 0} for k, v in viol.items()]
    return {"nome": "Carga", "nota": nota, "status": status(nota),
            "resumo": {"usuarios_virtuais": usuarios, "duracao_s": round(duracao, 1), "operacoes": len(saida),
                       "vazao_ops": round(len(saida) / duracao, 1), "latencia": resumo_latencia(todos),
                       "recusas_esperadas": recusas, "erros_inesperados": len(inesperados),
                       "taxa_erros_inesperados_pct": round(taxa_inesp, 2),
                       "codigos_inesperados": {str(k): inesperados.count(k) for k in set(inesperados)},
                       "violacoes_de_regra": total_viol},
            "detalhes": detalhes}
