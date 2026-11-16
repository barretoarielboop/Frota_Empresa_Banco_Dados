"""
07_benchmark_indices.py — mede o efeito dos índices com EXPLAIN ANALYZE.

Para cada experimento, cada cenário remove índices/restrições DENTRO de uma
transação (DROP ... ; medições ; ROLLBACK), de modo que o banco volta ao
estado original. Cada consulta roda 3x para aquecer o cache e depois 15x
medidas; reporta-se a mediana do "Execution Time" do PostgreSQL.

Uso:  python3 testes/07_benchmark_indices.py  [host] [usuario] [senha]
Saídas: evidencias/benchmark_indices.json e evidencias/planos/*.txt
"""
import json, os, statistics, sys
import psycopg2

HOST = sys.argv[1] if len(sys.argv) > 1 else "localhost"
USER = sys.argv[2] if len(sys.argv) > 2 else "postgres"
PWD = sys.argv[3] if len(sys.argv) > 3 else "postgres"
AQUEC, RODADAS = 3, 15
os.makedirs("evidencias/planos", exist_ok=True)

con = psycopg2.connect(host=HOST, user=USER, password=PWD, dbname="frota_db")
con.autocommit = False
cur = con.cursor()
cur.execute("SET search_path TO frota, public")
con.commit()

# parâmetros reais extraídos da base
cur.execute("""SELECT veiculo_id, data_hora_infracao FROM multa
               WHERE motorista_id IS NOT NULL ORDER BY data_hora_infracao DESC LIMIT 1""")
V_MULTA, TS_MULTA = cur.fetchone()
cur.execute("SELECT veiculo_id FROM viagem GROUP BY 1 ORDER BY count(*) DESC LIMIT 1")
V_TOP = cur.fetchone()[0]
con.commit()

DROP_GIST = "ALTER TABLE viagem DROP CONSTRAINT ex_viagem_veiculo"
DROP_GIST_M = "ALTER TABLE viagem DROP CONSTRAINT ex_viagem_motorista"
DROP_BTREE = "DROP INDEX idx_viagem_veiculo_saida"

EXPERIMENTOS = [
    dict(id="E1", nome="Identificar condutor de UMA multa (veículo + instante)",
         sql=f"SELECT motorista_id FROM viagem WHERE veiculo_id = {V_MULTA} "
             f"AND periodo @> '{TS_MULTA.isoformat()}'::timestamptz",
         cenarios=[("Sem índice", [DROP_GIST, DROP_GIST_M, DROP_BTREE]),
                   ("B-tree (veiculo_id, saida)", [DROP_GIST, DROP_GIST_M]),
                   ("GiST da restrição EXCLUDE", [DROP_BTREE])]),
    dict(id="E2", nome="Identificar condutor de TODAS as multas (junção)",
         sql="SELECT m.multa_id, v.motorista_id FROM multa m JOIN viagem v "
             "ON v.veiculo_id = m.veiculo_id AND v.periodo @> m.data_hora_infracao",
         cenarios=[("Sem índice", [DROP_GIST, DROP_GIST_M, DROP_BTREE]),
                   ("B-tree (veiculo_id, saida)", [DROP_GIST, DROP_GIST_M]),
                   ("GiST da restrição EXCLUDE", [DROP_BTREE])]),
    dict(id="E3", nome="Km rodados por um veículo em outubro/2026",
         sql=f"SELECT sum(km_chegada - km_saida) FROM viagem WHERE veiculo_id = {V_TOP} "
             "AND saida >= '2026-10-01' AND saida < '2026-11-01'",
         cenarios=[("Sem índice", [DROP_GIST, DROP_GIST_M, DROP_BTREE]),
                   ("B-tree (veiculo_id, saida)", [DROP_GIST, DROP_GIST_M])]),
    dict(id="E4", nome="Litros abastecidos por um veículo nos últimos 90 dias",
         sql=f"SELECT sum(litros), count(*) FROM abastecimento WHERE veiculo_id = {V_TOP} "
             "AND data_hora >= TIMESTAMPTZ '2026-11-16' - INTERVAL '90 days'",
         cenarios=[("Sem índice", ["DROP INDEX idx_abast_veiculo_data"]),
                   ("B-tree (veiculo_id, data_hora)", [])]),
    dict(id="E5", nome="Multas abertas com prazo vencendo em 10 dias",
         sql="SELECT auto_infracao, prazo_indicacao FROM multa WHERE situacao = 'aberta' "
             "AND prazo_indicacao <= DATE '2026-11-16' + 10",
         cenarios=[("Sem índice", ["DROP INDEX idx_multa_aberta_prazo"]),
                   ("Índice parcial (situacao = 'aberta')", [])]),
]

def mede(sql):
    tempos, plano_json = [], None
    for i in range(AQUEC + RODADAS):
        cur.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + sql)
        plano_json = cur.fetchone()[0][0]
        if i >= AQUEC:
            tempos.append(plano_json["Execution Time"])
    cur.execute("EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF) " + sql)
    texto = "\n".join(r[0] for r in cur.fetchall())
    def nos(p, acc):
        acc.append(p["Node Type"] + (f" [{p['Index Name']}]" if "Index Name" in p else ""))
        for c in p.get("Plans", []):
            nos(c, acc)
        return acc
    raiz = plano_json["Plan"]
    return dict(mediana_ms=round(statistics.median(tempos), 3),
                min_ms=round(min(tempos), 3), max_ms=round(max(tempos), 3),
                buffers=raiz.get("Shared Hit Blocks", 0) + raiz.get("Shared Read Blocks", 0),
                linhas=raiz.get("Actual Rows"), nos=nos(raiz, []), plano=texto)

resultados = []
for e in EXPERIMENTOS:
    for nome_c, drops in e["cenarios"]:
        for d in drops:
            cur.execute(d)
        r = mede(e["sql"])
        con.rollback()                       # restaura índices/restrições
        r.update(exp=e["id"], experimento=e["nome"], cenario=nome_c, sql=e["sql"])
        resultados.append(r)
        fn = f"evidencias/planos/{e['id']}_{nome_c.split(' ')[0].lower()}.txt"
        with open(fn, "w", encoding="utf-8") as f:
            f.write(f"-- {e['id']}: {e['nome']}\n-- Cenário: {nome_c}\n{e['sql']};\n\n{r['plano']}\n")
        print(f"{e['id']} | {nome_c:38s} | mediana {r['mediana_ms']:>9.3f} ms | buffers {r['buffers']:>6} | {' > '.join(r['nos'])}")

# custo de escrita: inserir 17.939 abastecimentos numa cópia com e sem índice
escrita = []
for nome_c, com_indice in [("Sem índice", False), ("Com B-tree (veiculo_id, data_hora)", True)]:
    tempos = []
    for i in range(6):
        cur.execute("CREATE TEMP TABLE ab_copia (veiculo_id int, motorista_id int, data_hora timestamptz, "
                    "litros numeric(7,2), km_odometro int) ON COMMIT DROP")
        if com_indice:
            cur.execute("CREATE INDEX ON ab_copia (veiculo_id, data_hora)")
        cur.execute("EXPLAIN (ANALYZE, FORMAT JSON) INSERT INTO ab_copia "
                    "SELECT veiculo_id, motorista_id, data_hora, litros, km_odometro FROM abastecimento")
        t = cur.fetchone()[0][0]["Execution Time"]
        con.rollback()
        if i > 0:
            tempos.append(t)
    escrita.append(dict(cenario=nome_c, mediana_ms=round(statistics.median(tempos), 3)))
    print(f"ESCRITA | {nome_c:38s} | mediana {statistics.median(tempos):9.3f} ms")

cur.execute("""SELECT c.relname, pg_relation_size(c.oid) FROM pg_class c
               JOIN pg_namespace n ON n.oid = c.relnamespace
               WHERE n.nspname='frota' AND c.relkind='i' ORDER BY 2 DESC""")
tamanhos = [dict(indice=a, bytes=b) for a, b in cur.fetchall()]
cur.execute("SELECT version()")
versao = cur.fetchone()[0]
con.rollback()

json.dump(dict(postgres=versao, rodadas=RODADAS, aquecimento=AQUEC, parametros=dict(
    veiculo_multa=V_MULTA, instante_multa=TS_MULTA.isoformat(), veiculo_top=V_TOP),
    consultas=resultados, escrita=escrita, tamanhos_indices=tamanhos),
    open("evidencias/benchmark_indices.json", "w", encoding="utf-8"), indent=2, ensure_ascii=False)
for t in tamanhos:
    print(f"{t['indice']:32s} {t['bytes']/1024:10.0f} kB")
