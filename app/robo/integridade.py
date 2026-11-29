"""
Etapa 1 — Integridade: casos válidos e inválidos para tipos, restrições e gatilhos.
Tudo roda numa transação desfeita no final; cada caso tem seu próprio SAVEPOINT.
"""
import random

import pymysql

from app.robo.base import Verificador, conexao_teste, cpf_valido, status

CAM = ("INSERT INTO caminhao (placa,renavam,marca,modelo,ano,tipo,capacidade_tanque_l,carga_max_kg,categoria_cnh_exigida,"
       "data_aquisicao) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'2024-01-01')")
MOT = ("INSERT INTO motorista (nome,cpf,cnh_numero,cnh_categoria,cnh_validade,data_admissao) "
       "VALUES (%s,%s,%s,%s,%s,'2020-01-01')")
VIA = ("INSERT INTO viagem (caminhao_id,motorista_id,saida,chegada,km_saida,km_chegada,origem,destino,carga_kg) "
       "VALUES (%s,%s,%s,%s,%s,%s,'Aracaju','Salvador',%s)")
ABA = ("INSERT INTO abastecimento (caminhao_id,motorista_id,data_hora,combustivel,litros,preco_litro,km_odometro,posto) "
       "VALUES (%s,%s,%s,%s,%s,%s,%s,'Posto Robô')")
MUL = ("INSERT INTO multa (auto_infracao,caminhao_id,data_hora_infracao,enquadramento,descricao,gravidade,fator,"
       "data_notificacao,situacao) VALUES (%s,%s,%s,'CTB art. 218, I','robô',%s,%s,%s,%s)")
MAN = ("INSERT INTO manutencao (caminhao_id,tipo,data_entrada,data_saida,km_caminhao,descricao,oficina) "
       "VALUES (%s,%s,%s,%s,100,'robô','Oficina Robô')")


def _fixtures(cur, rng):
    ids = {}
    for k, (placa, tipo, tanque, carga, cat) in {
        "T1": ("RBT1A11", "cavalo_mecanico", 600, 48000, "E"), "T2": ("RBT2B22", "truck", 300, 14000, "C"),
        "T3": ("RBT3C33", "cavalo_mecanico", 700, 48000, "E"), "T4": ("RBT4D44", "truck", 275, 14000, "C")}.items():
        cur.execute(CAM, (placa, str(rng.randint(10**10, 10**11 - 1)), "Robô", "Teste", 2022, tipo, tanque, carga, cat))
        ids[k] = cur.lastrowid
    for k, (nome, cat, val) in {"D1": ("José Robô", "E", "2029-05-01"), "D2": ("Márcia Robô", "C", "2029-05-01"),
                                "D3": ("Antônio Vencido", "E", "2026-11-01"), "D4": ("Carlos Robô", "E", "2029-05-01")}.items():
        cur.execute(MOT, (nome, cpf_valido(rng), str(rng.randint(10**10, 10**11 - 1)), cat, val))
        ids[k] = cur.lastrowid
    cur.execute(VIA, (ids["T1"], ids["D1"], "2026-12-10 08:00", "2026-12-10 12:00", 1000, 1300, 30000))
    return ids


def _casos(i):
    T1, T2, T3, T4, D1, D2, D3, D4 = (i[k] for k in ("T1", "T2", "T3", "T4", "D1", "D2", "D3", "D4"))
    ERR, CHK = ("erro", 1644), ("erro", 3819)
    cam = lambda placa="RBT9Z99", ren="90000000901", ano=2022, tipo="truck", tanque=300, carga=14000: \
        (CAM, (placa, ren, "X", "Y", ano, tipo, tanque, carga, "C"))
    v = lambda cam_, mot, s, c, ks, kc, carga=0: (VIA, (cam_, mot, s, c, ks, kc, carga))
    ult = "SELECT {} FROM {} WHERE {}_id = LAST_INSERT_ID()"
    return [
        # ---------------------------------------------------------------- tipos e domínios
        ("Tipos", "Placa fora do padrão (AB12345) recusada", [cam("AB12345")], CHK),
        ("Tipos", "Placa em minúsculas recusada", [cam("abc1d23")], CHK),
        ("Tipos", "Placa Mercosul (RIO2A18) aceita", [cam("RIO2A18")], ("ok", None)),
        ("Tipos", "RENAVAM com letras recusado", [cam(ren="9000000090A")], CHK),
        ("Tipos", "Ano de fabricação 1980 recusado", [cam(ano=1980)], CHK),
        ("Tipos", "Tanque de 0 L recusado", [cam(tanque=0)], CHK),
        ("Tipos", "Carga máxima de 80 t recusada", [cam(carga=80000)], CHK),
        ("Tipos", "Tipo de caminhão inexistente recusado (ENUM)", [cam(tipo="carreta")], ("erro", 1265)),
        ("Tipos", "CPF com dígito verificador errado recusado", [(MOT, ("X", "52998224726", "80000000901", "C", "2029-01-01"))], ERR),
        ("Tipos", "CPF com 11 dígitos iguais recusado", [(MOT, ("X", "11111111111", "80000000902", "C", "2029-01-01"))], ERR),
        ("Tipos", "Combustível inexistente recusado (ENUM)", [(ABA, (T2, D2, "2026-12-11 09:00", "gasolina", 100, 6, 10))], ("erro", 1265)),
        ("Tipos", "Valor total do abastecimento calculado (200 L × 6,199)",
         [(ABA, (T2, D2, "2026-12-11 09:00", "diesel_s10", "200.00", "6.199", 10))], ("ok", "1239.80"),
         (ult.format("valor_total", "abastecimento", "abastecimento"), None)),
        ("Tipos", "Litros arredondados para 2 casas (150,456 → 150,46)",
         [(ABA, (T2, D2, "2026-12-11 09:00", "diesel_s10", "150.456", "6", 10))], ("ok", "150.46"),
         (ult.format("litros", "abastecimento", "abastecimento"), None)),
        ("Tipos", "Coluna calculada não aceita valor manual",
         [("INSERT INTO abastecimento (caminhao_id,motorista_id,data_hora,combustivel,litros,preco_litro,km_odometro,posto,valor_total) "
           "VALUES (%s,%s,'2026-12-11 09:00','diesel_s10',100,6,10,'P',1)", (T2, D2))], ("erro", 3105)),
        # ---------------------------------------------------------------- restrições declarativas
        ("Restrições", "Placa duplicada recusada (UNIQUE)", [cam("RBT1A11", "90000000902")], ("erro", 1062)),
        ("Restrições", "Auto de infração duplicado recusado (UNIQUE)",
         [(MUL, ("RB0001", T1, "2026-12-10 09:00", "leve", 1, "2026-12-15", "aberta")),
          (MUL, ("RB0001", T1, "2026-12-10 10:00", "leve", 1, "2026-12-15", "aberta"))], ("erro", 1062)),
        ("Restrições", "Viagem com caminhão inexistente recusada (FK)", [v(999999, D1, "2026-12-12 08:00", "2026-12-12 09:00", 0, 10)], ("erro", 1452)),
        ("Restrições", "Viagem sem motorista recusada (NOT NULL)", [v(T2, None, "2026-12-12 08:00", "2026-12-12 09:00", 0, 10)], ("erro", 1048)),
        ("Restrições", "Chegada antes da saída recusada (CHECK)", [v(T2, D2, "2026-12-12 10:00", "2026-12-12 09:00", 0, 10)], CHK),
        ("Restrições", "Km de chegada menor que o de saída recusado", [v(T2, D2, "2026-12-12 08:00", "2026-12-12 09:00", 100, 50)], CHK),
        ("Restrições", "Encerrar viagem sem km de chegada recusado", [v(T2, D2, "2026-12-12 08:00", "2026-12-12 09:00", 100, None)], CHK),
        ("Restrições", "Excluir motorista com viagens recusado (RESTRICT)", [("DELETE FROM motorista WHERE motorista_id=%s", (D1,))], ("erro", 1451)),
        ("Restrições", "Fator multiplicador em infração leve recusado",
         [(MUL, ("RB0002", T1, "2026-12-10 09:00", "leve", 3, "2026-12-15", "aberta"))], CHK),
        ("Restrições", "Notificação anterior à infração recusada",
         [(MUL, ("RB0003", T1, "2026-12-10 09:00", "leve", 1, "2026-12-01", "aberta"))], CHK),
        ("Restrições", "Multa 'indicada' sem condutor recusada",
         [(MUL, ("RB0004", T1, "2026-12-10 23:00", "leve", 1, "2026-12-15", "indicada"))], CHK),
        # ---------------------------------------------------------------- gatilhos
        ("Gatilhos", "Caminhão em duas viagens sobrepostas recusado", [v(T1, D4, "2026-12-10 10:00", "2026-12-10 14:00", 1300, 1400)], ERR),
        ("Gatilhos", "Motorista em dois caminhões ao mesmo tempo recusado", [v(T3, D1, "2026-12-10 11:00", "2026-12-10 13:00", 0, 50)], ERR),
        ("Gatilhos", "Viagem que começa quando a anterior termina aceita", [v(T1, D4, "2026-12-10 12:00", "2026-12-10 13:00", 1300, 1350)], ("ok", None)),
        ("Gatilhos", "Viagem em andamento bloqueia o caminhão",
         [v(T2, D2, "2026-12-13 08:00", None, 500, None), v(T2, D4, "2026-12-14 08:00", "2026-12-14 09:00", 600, 650)], ERR),
        ("Gatilhos", "Motorista com CNH vencida recusado", [v(T3, D3, "2026-12-12 08:00", "2026-12-12 10:00", 0, 80)], ERR),
        ("Gatilhos", "CNH C em cavalo mecânico (exige E) recusada", [v(T3, D2, "2026-12-12 08:00", "2026-12-12 10:00", 0, 80)], ERR),
        ("Gatilhos", "Carga acima da capacidade recusada (20 t em truck de 14 t)", [v(T2, D2, "2026-12-12 08:00", "2026-12-12 10:00", 0, 80, 20000)], ERR),
        ("Gatilhos", "Odômetro regressivo entre viagens recusado", [v(T1, D1, "2026-12-11 08:00", "2026-12-11 10:00", 900, 950)], ERR),
        ("Gatilhos", "Caminhão na oficina muda de situação",
         [(MAN, (T4, "corretiva", "2026-12-14", None))], ("ok", "em_manutencao"),
         ("SELECT status FROM caminhao WHERE caminhao_id=%s", (T4,))),
        ("Gatilhos", "Caminhão na oficina não sai em viagem",
         [(MAN, (T4, "corretiva", "2026-12-14", None)), v(T4, D2, "2026-12-15 08:00", "2026-12-15 10:00", 100, 150)], ERR),
        ("Gatilhos", "Duas manutenções no mesmo período recusadas",
         [(MAN, (T2, "preventiva", "2026-12-20", "2026-12-22")), (MAN, (T2, "corretiva", "2026-12-21", "2026-12-21"))], ERR),
        ("Gatilhos", "Abastecimento maior que o tanque recusado (400 L em 300 L)",
         [(ABA, (T2, D2, "2026-12-11 09:00", "diesel_s10", 400, 6, 10))], ERR),
        ("Gatilhos", "ARLA 32 acima de 100 L recusado", [(ABA, (T1, D1, "2026-12-11 09:00", "arla32", 150, 4, 10))], ERR),
        ("Gatilhos", "Odômetro regressivo no abastecimento recusado",
         [(ABA, (T2, D2, "2026-12-11 09:00", "diesel_s10", 100, 6, 5000)),
          (ABA, (T2, D2, "2026-12-11 15:00", "diesel_s10", 100, 6, 4000))], ERR),
        # ---------------------------------------------------------------- multas
        ("Multas", "Condutor identificado pela viagem (10h30 → José Robô)",
         [(MUL, ("RB0010", T1, "2026-12-10 10:30", "media", 1, "2026-12-15", "aberta"))], ("ok", "José Robô"),
         ("SELECT mo.nome FROM multa mu JOIN motorista mo USING (motorista_id) WHERE mu.auto_infracao='RB0010'", None)),
        ("Multas", "Infração no instante da chegada vai para a viagem seguinte",
         [v(T1, D4, "2026-12-10 12:00", "2026-12-10 13:00", 1300, 1350),
          (MUL, ("RB0011", T1, "2026-12-10 12:00", "leve", 1, "2026-12-15", "aberta"))], ("ok", "Carlos Robô"),
         ("SELECT mo.nome FROM multa mu JOIN motorista mo USING (motorista_id) WHERE mu.auto_infracao='RB0011'", None)),
        ("Multas", "Infração fora de viagem fica sem condutor (alerta)",
         [(MUL, ("RB0012", T1, "2026-12-10 23:00", "grave", 1, "2026-12-15", "aberta"))], ("ok", "NULL"),
         ("SELECT motorista_id FROM multa WHERE auto_infracao='RB0012'", None)),
        ("Multas", "Gravíssima com fator 3: R$ 880,41 e 7 pontos",
         [(MUL, ("RB0013", T1, "2026-12-10 09:00", "gravissima", 3, "2026-12-15", "aberta"))], ("ok", "880.41/7"),
         ("SELECT CONCAT(valor,'/',pontos) FROM multa WHERE auto_infracao='RB0013'", None)),
        ("Multas", "Prazo de indicação = notificação + 30 dias",
         [(MUL, ("RB0014", T1, "2026-12-10 09:00", "media", 1, "2026-12-15", "aberta"))], ("ok", "2027-01-14"),
         ("SELECT prazo_indicacao FROM multa WHERE auto_infracao='RB0014'", None)),
    ]


def executar(rng: random.Random) -> dict:
    v = Verificador()
    conn = conexao_teste()
    try:
        with conn.cursor() as cur:
            ids = _fixtures(cur, rng)
            for caso in _casos(ids):
                cat, desc, passos, esperado = caso[:4]
                valor_sql = caso[4] if len(caso) > 4 else None
                cur.execute("SAVEPOINT caso")
                obtido, msg = ("ok", None), ""
                try:
                    for sql, args in passos:
                        cur.execute(sql, args)
                    if valor_sql:
                        cur.execute(*valor_sql) if valor_sql[1] else cur.execute(valor_sql[0])
                        linha = cur.fetchone()
                        valor = list(linha.values())[0] if linha else None
                        obtido = ("ok", "NULL" if valor is None else str(valor))
                except pymysql.MySQLError as e:
                    obtido, msg = ("erro", e.args[0]), str(e.args[1]) if len(e.args) > 1 else ""
                finally:
                    cur.execute("ROLLBACK TO SAVEPOINT caso")
                v.registra(cat, desc, esperado, obtido, msg)
    finally:
        conn.rollback()
        conn.close()
    # controle negativo: o próprio verificador precisa reprovar uma expectativa errada
    ctrl = Verificador()
    ctrl.registra("controle", "x", ("erro", 1644), ("ok", None))
    v.casos.append({"categoria": "Autoverificação", "descricao": "Controle negativo: expectativa errada é reprovada",
                    "esperado": "reprovado", "obtido": "reprovado" if not ctrl.casos[0]["passou"] else "aprovado",
                    "mensagem": "", "passou": not ctrl.casos[0]["passou"]})
    n_ok = sum(c["passou"] for c in v.casos)
    nota = round(100 * n_ok / len(v.casos))
    return {"nome": "Integridade", "nota": nota, "status": status(nota),
            "resumo": {"casos": len(v.casos), "aprovados": n_ok, "reprovados": len(v.casos) - n_ok},
            "detalhes": v.casos}
