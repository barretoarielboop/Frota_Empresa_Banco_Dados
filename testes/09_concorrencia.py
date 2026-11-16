"""
09_concorrencia.py — duas sessões simultâneas tentando gravar dados conflitantes.

C1: EXCLUDE sob concorrência — sessão A grava viagem (sem COMMIT); sessão B
    grava viagem sobreposta do mesmo veículo. Esperado: B fica bloqueada até
    A confirmar e então falha com 23P01.
C2: Gatilho de odômetro sob concorrência — A grava viagem às 14h com km 2000
    (sem COMMIT); B grava viagem às 15h com km_saida 1500. B não enxerga a
    linha de A (isolamento READ COMMITTED), então o gatilho NÃO detecta a
    regressão. Demonstra o limite de regras implementadas em gatilho.
Os dados de teste são removidos ao final.
"""
import sys, threading, time
import psycopg2

ARGS = dict(host="localhost", user="postgres", password="postgres", dbname="frota_db")
if len(sys.argv) > 3:
    ARGS.update(host=sys.argv[1], user=sys.argv[2], password=sys.argv[3])

def conecta():
    c = psycopg2.connect(**ARGS)
    c.cursor().execute("SET search_path TO frota, public")
    c.commit()
    return c

adm = conecta(); cur = adm.cursor()
cur.execute("""INSERT INTO veiculo (placa,renavam,marca,modelo,ano_fabricacao,combustivel,capacidade_tanque,categoria_exigida,data_aquisicao)
               VALUES ('TST5C00','90000000099','Fiat','Strada (concorrência)',2022,'flex',50,'B','2024-01-01') RETURNING veiculo_id""")
V = cur.fetchone()[0]
cur.execute("""INSERT INTO motorista (nome,cpf,cnh_numero,cnh_categoria,cnh_validade,data_admissao) VALUES
               ('Conc A','99722003372','80000000098','B','2029-01-01','2024-01-01'),
               ('Conc B','22453832301','80000000099','B','2029-01-01','2024-01-01') RETURNING motorista_id""")
MA, MB = [r[0] for r in cur.fetchall()]
adm.commit()

INS = """INSERT INTO viagem (veiculo_id,motorista_id,saida,chegada,km_saida,km_chegada,origem,destino)
         VALUES (%s,%s,%s,%s,%s,%s,'Aracaju','Lagarto')"""

def cenario(nome, a_args, b_args):
    print(f"\n=== {nome} ===")
    a, b = conecta(), conecta()
    a.cursor().execute(INS, a_args)
    print("[A] INSERT executado, transação ainda aberta (sem COMMIT)")
    res = {}
    def sessao_b():
        t0 = time.time()
        try:
            b.cursor().execute(INS, b_args); b.commit()
            res["b"] = f"aceito (COMMIT) após {time.time()-t0:.2f} s"
        except psycopg2.Error as e:
            b.rollback()
            res["b"] = f"REJEITADO após {time.time()-t0:.2f} s — SQLSTATE {e.pgcode}: {e.diag.message_primary}"
    th = threading.Thread(target=sessao_b); th.start()
    time.sleep(1.5)
    print(f"[B] após 1,5 s: {'BLOQUEADA aguardando A' if th.is_alive() else 'já terminou'}")
    a.commit(); print("[A] COMMIT")
    th.join()
    print(f"[B] {res['b']}")
    a.close(); b.close()

cenario("C1 — EXCLUDE: mesmo veículo, horários sobrepostos, duas sessões",
        (V, MA, "2026-11-20 08:00-03", "2026-11-20 12:00-03", 1000, 1100),
        (V, MB, "2026-11-20 10:00-03", "2026-11-20 13:00-03", 1100, 1150))
cenario("C2 — Gatilho de odômetro: viagens em sequência, duas sessões",
        (V, MA, "2026-11-21 14:00-03", "2026-11-21 15:00-03", 2000, 2050),
        (V, MB, "2026-11-21 15:30-03", "2026-11-21 16:30-03", 1500, 1560))

cur.execute("""SELECT to_char(saida,'DD/MM HH24:MI'), km_saida, km_chegada FROM viagem
               WHERE veiculo_id=%s ORDER BY saida""", (V,))
print("\nViagens gravadas para TST5C00 (saída, km_saida, km_chegada):")
for r in cur.fetchall():
    print("  ", r)
cur.execute("DELETE FROM viagem WHERE veiculo_id=%s", (V,))
cur.execute("DELETE FROM motorista WHERE motorista_id IN (%s,%s)", (MA, MB))
cur.execute("DELETE FROM veiculo WHERE veiculo_id=%s", (V,))
adm.commit()
print("\nDados de teste removidos.")
