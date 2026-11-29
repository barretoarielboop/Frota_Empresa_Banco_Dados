"""
Gerador de dados sintéticos — Transportadora fictícia "TransSergipe", Aracaju/SE.

Simula 3 anos de operação (28/11/2023 a 27/11/2026) de 40 caminhões e 70
motoristas, com uma simulação por eventos: cada caminhão e cada motorista
só faz uma viagem por vez, o odômetro sempre cresce, o tanque nunca é
excedido e a CNH sempre é compatível. Todos os registros passam pelos
gatilhos do banco na carga.

Anomalias plantadas de propósito (registradas em dados/gabarito.json):
  * 3 caminhões passam a gastar 35% mais diesel por km a partir de 15/06/2026;
  * ~5% das multas acontecem de madrugada, sem viagem registrada;
  * 3 caminhões deixam de fazer revisão preventiva a partir de 01/08/2026.

Uso direto:  python dados/gerar_dados.py   (mostra o resumo, sem gravar no banco)
"""
import heapq
import json
import random
from datetime import date, datetime, timedelta
from pathlib import Path

INICIO = datetime(2023, 11, 28, 5, 0)
FIM = datetime(2026, 11, 27, 22, 0)
REF = date(2026, 11, 28)          # "hoje" para situação das multas
INICIO_ANOMALIA_CONSUMO = datetime(2026, 6, 15)
INICIO_SEM_REVISAO = datetime(2026, 8, 1)

MODELOS = [  # marca, modelo, tipo, tanque L, carga kg, cat, revisão km, km/L, qtd, raio
    ("Volkswagen", "Delivery 11.180", "toco", 150.0, 7000, "C", 20000, 5.4, 6, "regional"),
    ("Mercedes-Benz", "Atego 2426", "truck", 300.0, 14000, "C", 20000, 3.6, 7, "regional"),
    ("Volkswagen", "Constellation 24.280", "truck", 275.0, 14000, "C", 20000, 3.5, 5, "regional"),
    ("Volvo", "VM 330 8x2", "bitruck", 400.0, 22000, "C", 25000, 3.0, 4, "regional"),
    ("Scania", "R 450 6x2", "cavalo_mecanico", 700.0, 48000, "E", 30000, 2.4, 7, "longo"),
    ("Volvo", "FH 540 6x4", "cavalo_mecanico", 900.0, 48000, "E", 30000, 2.2, 6, "longo"),
    ("Mercedes-Benz", "Actros 2651", "cavalo_mecanico", 760.0, 48000, "E", 30000, 2.3, 5, "longo"),
]
DESTINOS = {  # km a partir de Aracaju (aprox. rodoviário)
    "regional": {"Itabaiana": 55, "Lagarto": 75, "Estância": 70, "Propriá": 100, "Tobias Barreto": 125,
                 "Simão Dias": 105, "Maceió": 280, "Feira de Santana": 280, "Salvador": 330,
                 "Nossa Senhora da Glória": 125, "Canindé de São Francisco": 210},
    "longo": {"Salvador": 330, "Recife": 500, "Maceió": 280, "Petrolina": 570, "Vitória da Conquista": 600,
              "João Pessoa": 610, "Feira de Santana": 280, "Natal": 790, "Montes Claros": 1050,
              "Belo Horizonte": 1580, "Juazeiro": 560},
}
CARGAS = ["Cimento", "Bebidas", "Alimentos secos", "Fertilizante", "Material de construção",
          "Produtos de limpeza", "Suco de laranja", "Eletrodomésticos", "Embalagens", "Coco seco"]
POSTOS = ["Posto Graal BR-101 Estância", "Posto Atalaia", "Posto Ipiranga BR-235", "Posto Petrobras Socorro",
          "Posto Shell Simões Filho", "Posto Rede Rodoviária Feira", "Posto Caminhoneiro Maceió"]
OFICINAS = {"Volkswagen": "Concessionária VW Caminhões Aracaju", "Mercedes-Benz": "Concessionária Mercedes-Benz SE",
            "Volvo": "Concessionária Volvo Nordeste", "Scania": "Concessionária Scania Aracaju"}
CORRETIVAS = ["Troca de embreagem", "Reparo no sistema de freios", "Substituição de pneus", "Reparo elétrico",
              "Reparo na suspensão a ar", "Troca de bateria", "Reparo no arrefecimento", "Troca de lonas de freio"]
NOMES = ["José", "João", "Antônio", "Francisco", "Carlos", "Paulo", "Pedro", "Lucas", "Luiz", "Marcos",
         "Gabriel", "Rafael", "Daniel", "Marcelo", "Bruno", "Eduardo", "Felipe", "Raimundo", "Rodrigo", "Manoel",
         "Márcia", "Ana", "Juliana", "Cícero", "Edvaldo", "Genivaldo", "Josivaldo", "Adailton", "Erivaldo", "Fábio"]
SOBRENOMES = ["Santos", "Oliveira", "Souza", "Lima", "Costa", "Almeida", "Barreto", "Menezes", "Prado",
              "Rocha", "Teles", "Andrade", "Sobral", "Machado", "Dantas", "Nascimento", "Feitosa", "Góis"]
INFRACOES = [  # enquadramento, descrição, gravidade, fator, peso
    ("CTB art. 218, I", "Velocidade superior à máxima em até 20%", "media", 1, 40),
    ("CTB art. 218, II", "Velocidade superior à máxima entre 20% e 50%", "grave", 1, 12),
    ("CTB art. 218, III", "Velocidade superior à máxima em mais de 50%", "gravissima", 3, 3),
    ("CTB art. 208", "Avançar o sinal vermelho do semáforo", "gravissima", 1, 8),
    ("CTB art. 252, par. único", "Dirigir segurando telefone celular", "gravissima", 1, 8),
    ("CTB art. 167", "Deixar de usar o cinto de segurança", "grave", 1, 7),
    ("CTB art. 231, V", "Transitar com excesso de peso", "media", 1, 12),
    ("CTB art. 232", "Conduzir sem documento de porte obrigatório", "leve", 1, 10),
]


def _cpf(rng):
    while True:
        n = [rng.randint(0, 9) for _ in range(9)]
        if len(set(n)) > 1:
            break
    for k in (10, 11):
        s = sum(d * w for d, w in zip(n, range(k, 1, -1)))
        dv = (s * 10) % 11
        n.append(0 if dv == 10 else dv)
    return "".join(map(str, n))


def _placa(rng, usadas):
    L = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    while True:
        p = rng.choice(["QK", "QM", "RI", "SG", "TJ"]) + rng.choice(L) + str(rng.randint(0, 9)) + rng.choice(L) + f"{rng.randint(0, 99):02d}"
        if p not in usadas:
            usadas.add(p)
            return p


def gerar(semente: int = 28, escala: float = 1.0) -> dict:
    """Gera todos os registros. escala < 1 reduz a frota e o período (usado pelo robô)."""
    rng = random.Random(semente)
    fim = INICIO + (FIM - INICIO) * escala
    caminhoes, placas = [], set()
    for marca, modelo, tipo, tanque, carga, cat, rev, kml, qtd, raio in MODELOS:
        for _ in range(max(1, round(qtd * min(1, escala * 2)))):
            caminhoes.append(dict(
                id=len(caminhoes) + 1, placa=_placa(rng, placas), renavam=str(rng.randint(10**10, 10**11 - 1)),
                marca=marca, modelo=modelo, ano=rng.randint(2018, 2023), tipo=tipo, tanque=tanque, carga=carga,
                cat=cat, rev=rev, kml=kml * rng.uniform(0.95, 1.05), raio=raio, km=rng.randint(40000, 350000),
                aquis=date(2023, rng.randint(1, 10), rng.randint(1, 28))))
    ids = [c["id"] for c in caminhoes]
    suspeitos = set(rng.sample([c["id"] for c in caminhoes], 3))
    sem_revisao = set(rng.sample([i for i in ids if i not in suspeitos], 3))

    n_mot = max(6, round(70 * min(1, escala * 2)))
    cats = (["C"] * 25 + ["D"] * 10 + ["E"] * 35)[:n_mot] if n_mot >= 70 else (["C"] * (n_mot // 2) + ["E"] * (n_mot - n_mot // 2))
    motoristas = []
    for i, c in enumerate(cats, start=1):
        motoristas.append(dict(id=i, nome=f"{rng.choice(NOMES)} {rng.choice(SOBRENOMES)} {rng.choice(SOBRENOMES)}",
                               cpf=_cpf(rng), cnh=str(rng.randint(10**10, 10**11 - 1)), cat=c,
                               validade=date(2027, 1, 1) + timedelta(days=rng.randint(0, 1400)),
                               admissao=date(2015, 1, 1) + timedelta(days=rng.randint(0, 3000)), desligado=None))
    for m in rng.sample(motoristas[5:], 2) if len(motoristas) > 10 else []:   # 2 desligados em mar/2026
        m["desligado"] = datetime(2026, 3, rng.randint(1, 28))
    ordem = {"C": 0, "D": 1, "E": 2}
    for c in caminhoes:   # motorista "titular" de cada caminhão
        cand = [m for m in motoristas if ordem[m["cat"]] >= ordem[c["cat"]]]
        c["titular"] = cand[(c["id"] * 7) % len(cand)]["id"]

    viagens, abastecimentos, manutencoes = [], [], []
    livre_mot = {m["id"]: INICIO for m in motoristas}
    est = {c["id"]: dict(km=c["km"], km_prev=c["km"] - rng.randint(0, c["rev"] // 2), diesel=0.0, oficina_ate=None)
           for c in caminhoes}
    fila = [(INICIO + timedelta(minutes=rng.randint(0, 180)), c["id"]) for c in caminhoes]
    heapq.heapify(fila)
    por_id = {c["id"]: c for c in caminhoes}
    mot_por_id = {m["id"]: m for m in motoristas}

    def ajusta_horario(t):
        if t.hour >= 21 or t.hour < 5:
            t = (t + timedelta(days=1 if t.hour >= 21 else 0)).replace(hour=5, minute=rng.choice([0, 15, 30]))
        if t.weekday() == 6 and rng.random() < 0.8:
            t = (t + timedelta(days=1)).replace(hour=5, minute=rng.choice([0, 30]))
        return t

    while fila:
        t, cid = heapq.heappop(fila)
        if t >= fim:
            continue
        c, st = por_id[cid], est[cid]
        t = ajusta_horario(t)
        # revisão preventiva vencida → oficina por 1–2 dias
        esquecido = cid in sem_revisao and t >= INICIO_SEM_REVISAO
        if st["km"] - st["km_prev"] >= c["rev"] and not esquecido:
            dias = rng.randint(1, 2)
            manutencoes.append(dict(c=cid, tipo="preventiva", ent=t.date(), sai=t.date() + timedelta(days=dias - 1),
                                    km=st["km"], desc=f"Revisão de {c['rev'] // 1000} mil km: óleo, filtros, freios e lubrificação",
                                    oficina=OFICINAS[c["marca"]],
                                    custo=round(rng.uniform(1800, 3200) * (2.2 if c["cat"] == "E" else 1), 2)))
            st["km_prev"] = st["km"]
            heapq.heappush(fila, (datetime.combine(t.date() + timedelta(days=dias), datetime.min.time()).replace(hour=6), cid))
            continue
        if rng.random() < 0.006:   # corretiva
            dias = rng.randint(1, 5)
            sai = t.date() + timedelta(days=dias - 1)
            aberta = datetime.combine(sai, datetime.min.time()) >= fim
            manutencoes.append(dict(c=cid, tipo="corretiva", ent=t.date(), sai=None if aberta else sai, km=st["km"],
                                    desc=rng.choice(CORRETIVAS), oficina=rng.choice(["Oficina Diesel Center", "Retífica Siqueira Campos",
                                    "Auto Peças e Serviços Bom Jesus"]), custo=round(rng.uniform(600, 9500), 2)))
            if not aberta:
                heapq.heappush(fila, (datetime.combine(sai + timedelta(days=1), datetime.min.time()).replace(hour=6), cid))
            continue
        # escolhe motorista livre (prefere o titular)
        aptos = [m for m in motoristas if ordem[m["cat"]] >= ordem[c["cat"]] and livre_mot[m["id"]] <= t
                 and (m["desligado"] is None or t < m["desligado"])]
        if not aptos:
            heapq.heappush(fila, (t + timedelta(hours=1), cid))
            continue
        tit = [m for m in aptos if m["id"] == c["titular"]]
        mot = tit[0] if tit else rng.choice(aptos)
        # ida e volta a partir de Aracaju
        destino, dist = rng.choice(list(DESTINOS[c["raio"]].items()))
        t = t.replace(second=0, microsecond=0)
        # ida e volta precisam terminar antes do fim da simulação
        if t + timedelta(hours=2 * dist / 50 + 14) >= fim:
            continue
        for perna, (orig, dest) in enumerate([("Aracaju", destino), (destino, "Aracaju")]):
            d = int(dist * rng.uniform(0.98, 1.06))
            dur = timedelta(minutes=int(d / rng.uniform(55, 68) * 60) + rng.randint(20, 60) + (d // 250) * 40)
            t = t.replace(second=0, microsecond=0)
            carga = int(c["carga"] * (rng.uniform(0.55, 1.0) if perna == 0 else rng.uniform(0.0, 0.6)))
            km_s = st["km"]; st["km"] += d
            viagens.append(dict(c=cid, m=mot["id"], saida=t, chegada=t + dur, km_s=km_s, km_c=st["km"],
                                orig=orig, dest=dest, carga=carga, desc=rng.choice(CARGAS) if carga else None))
            kml = c["kml"] * rng.uniform(0.93, 1.07) * (1.0 if carga < c["carga"] * 0.5 else 0.92)
            if cid in suspeitos and t >= INICIO_ANOMALIA_CONSUMO:
                kml /= 1.35
            st["diesel"] += d / kml
            t = t + dur
            if st["diesel"] > c["tanque"] * rng.uniform(0.55, 0.75):
                ah = (t + timedelta(minutes=rng.randint(5, 20))).replace(second=0, microsecond=0)
                litros = round(min(st["diesel"], c["tanque"]), 2)
                abastecimentos.append(dict(c=cid, m=mot["id"], dh=ah, comb="diesel_s10" if rng.random() < 0.9 else "diesel_s500",
                                           litros=litros, preco=_preco(rng, ah), km=st["km"], posto=rng.choice(POSTOS)))
                if c["cat"] == "E" and rng.random() < 0.5:
                    abastecimentos.append(dict(c=cid, m=mot["id"], dh=ah + timedelta(minutes=8), comb="arla32",
                                               litros=round(min(litros * 0.05, 100), 2), preco=round(rng.uniform(3.6, 4.4), 3),
                                               km=st["km"], posto=abastecimentos[-1]["posto"]))
                st["diesel"] = 0.0
                t = ah + timedelta(minutes=25)
            # descanso no destino (longa distância) ou intervalo curto (regional)
            t = t + (timedelta(minutes=rng.randint(480, 660)) if d > 400 else timedelta(minutes=rng.randint(30, 120)))
        livre_mot[mot["id"]] = t + timedelta(hours=rng.uniform(0.5, 3) if dist < 300 else rng.uniform(10, 14))
        heapq.heappush(fila, (t + timedelta(minutes=rng.randint(30, 240)), cid))

    # 3 viagens em andamento agora (saída ontem/hoje, sem chegada)
    andamento = []
    for c in rng.sample([c for c in caminhoes if est[c["id"]]["oficina_ate"] is None], min(3, len(caminhoes))):
        ult = max((v for v in viagens if v["c"] == c["id"]), key=lambda v: v["saida"], default=None)
        ini = (FIM - timedelta(hours=rng.randint(2, 10))).replace(minute=0)
        aptos = [m for m in motoristas if ordem[m["cat"]] >= ordem[c["cat"]] and livre_mot[m["id"]] <= ini and m["desligado"] is None]
        if ult and ult["chegada"] + timedelta(hours=1) <= ini and aptos and not any(m["c"] == c["id"] and m["sai"] is None for m in manutencoes):
            m = aptos[0]
            livre_mot[m["id"]] = datetime(9999, 1, 1)
            andamento.append(dict(c=c["id"], m=m["id"], saida=ini, chegada=None, km_s=est[c["id"]]["km"], km_c=None,
                                  orig="Aracaju", dest=rng.choice(list(DESTINOS[c["raio"]])), carga=int(c["carga"] * 0.8),
                                  desc=rng.choice(CARGAS)))
    viagens += andamento

    # multas: ~1% das viagens; 5% fora de qualquer viagem (madrugada)
    pesos = [i[4] for i in INFRACOES]
    uso = {}
    for v in viagens:
        uso.setdefault(v["c"], []).append((v["saida"], v["chegada"] or datetime(9999, 1, 1)))
    multas, fora = [], 0
    fechadas = [v for v in viagens if v["chegada"]]
    for k in range(int(len(fechadas) * 0.01)):
        enq, desc, grav, fator, _ = rng.choices(INFRACOES, weights=pesos)[0]
        if rng.random() < 0.05:
            cid = rng.choice(ids)
            while True:
                d0 = INICIO + timedelta(days=rng.randint(0, (fim - INICIO).days - 1))
                inst = d0.replace(hour=rng.choice([23, 0, 1, 2, 3]), minute=rng.randint(0, 59))
                if not any(a <= inst < b for a, b in uso.get(cid, [])):
                    break
            fora += 1
        else:
            v = rng.choice(fechadas)
            cid = v["c"]
            seg = int((v["chegada"] - v["saida"]).total_seconds())
            inst = v["saida"] + timedelta(seconds=rng.randint(60, seg - 60))
        notif = inst.date() + timedelta(days=rng.randint(8, 30))
        situ = "aberta" if notif + timedelta(days=30) >= REF else rng.choices(["paga", "recorrida", "indicada"], weights=[80, 8, 12])[0]
        multas.append(dict(auto=f"SE{inst:%y}{k + 1:06d}", c=cid, dh=inst, enq=enq, desc=desc, grav=grav, fator=fator,
                           notif=notif, situ=situ))

    gab = dict(caminhoes=len(caminhoes), motoristas=len(motoristas), viagens=len(viagens),
               viagens_em_andamento=len(andamento), abastecimentos=len(abastecimentos), multas=len(multas),
               manutencoes=len(manutencoes), multas_fora_de_viagem=fora,
               placas_consumo_suspeito=sorted(por_id[i]["placa"] for i in suspeitos),
               placas_sem_revisao=sorted(por_id[i]["placa"] for i in sem_revisao),
               motoristas_desligados=sorted(m["nome"] for m in motoristas if m["desligado"]))
    return dict(caminhoes=caminhoes, motoristas=motoristas, viagens=sorted(viagens, key=lambda v: v["saida"]),
                abastecimentos=sorted(abastecimentos, key=lambda a: a["dh"]), multas=sorted(multas, key=lambda m: m["dh"]),
                manutencoes=sorted(manutencoes, key=lambda m: m["ent"]), gabarito=gab)


def _preco(rng, dh):
    meses = (dh.year - 2023) * 12 + dh.month
    return round(5.89 * (1 + 0.003 * meses) * rng.uniform(0.97, 1.03), 3)


def carregar(conn, d: dict, verbose: bool = True, lote: int = 2000, salvar_gabarito: bool = True) -> dict:
    """Insere tudo no banco aberto em `conn`, com os gatilhos ativos. Retorna as contagens."""
    def em_lotes(sql, linhas):
        with conn.cursor() as cur:
            for i in range(0, len(linhas), lote):
                cur.executemany(sql, linhas[i:i + lote])
        conn.commit()

    em_lotes("INSERT INTO caminhao (caminhao_id,placa,renavam,marca,modelo,ano,tipo,capacidade_tanque_l,carga_max_kg,"
             "categoria_cnh_exigida,intervalo_revisao_km,data_aquisicao) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
             [(c["id"], c["placa"], c["renavam"], c["marca"], c["modelo"], c["ano"], c["tipo"], c["tanque"], c["carga"],
               c["cat"], c["rev"], c["aquis"]) for c in d["caminhoes"]])
    em_lotes("INSERT INTO motorista (motorista_id,nome,cpf,cnh_numero,cnh_categoria,cnh_validade,data_admissao) "
             "VALUES (%s,%s,%s,%s,%s,%s,%s)",
             [(m["id"], m["nome"], m["cpf"], m["cnh"], m["cat"], m["validade"], m["admissao"]) for m in d["motoristas"]])
    em_lotes("INSERT INTO viagem (caminhao_id,motorista_id,saida,chegada,km_saida,km_chegada,origem,destino,carga_kg,"
             "descricao_carga) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
             [(v["c"], v["m"], v["saida"], v["chegada"], v["km_s"], v["km_c"], v["orig"], v["dest"], v["carga"], v["desc"])
              for v in d["viagens"]])
    em_lotes("INSERT INTO abastecimento (caminhao_id,motorista_id,data_hora,combustivel,litros,preco_litro,km_odometro,posto) "
             "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
             [(a["c"], a["m"], a["dh"], a["comb"], a["litros"], a["preco"], a["km"], a["posto"]) for a in d["abastecimentos"]])
    # multas 'indicada' precisam de condutor: o gatilho preenche; as sem condutor ficam 'aberta'/'paga'
    em_lotes("INSERT INTO multa (auto_infracao,caminhao_id,data_hora_infracao,enquadramento,descricao,gravidade,fator,"
             "data_notificacao,situacao) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'aberta')",
             [(m["auto"], m["c"], m["dh"], m["enq"], m["desc"], m["grav"], m["fator"], m["notif"]) for m in d["multas"]])
    with conn.cursor() as cur:
        for m in d["multas"]:
            if m["situ"] != "aberta":
                cur.execute("UPDATE multa SET situacao = IF(%s='indicada' AND motorista_id IS NULL,'paga',%s) "
                            "WHERE auto_infracao=%s", (m["situ"], m["situ"], m["auto"]))
    conn.commit()
    em_lotes("INSERT INTO manutencao (caminhao_id,tipo,data_entrada,data_saida,km_caminhao,descricao,oficina,custo) "
             "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
             [(m["c"], m["tipo"], m["ent"], m["sai"], m["km"], m["desc"], m["oficina"], m["custo"]) for m in d["manutencoes"]])
    with conn.cursor() as cur:
        for m in d["motoristas"]:
            if m["desligado"]:
                cur.execute("UPDATE motorista SET ativo = FALSE WHERE motorista_id = %s", (m["id"],))
        cur.execute("ANALYZE TABLE caminhao, motorista, viagem, abastecimento, multa, manutencao")
        cur.fetchall()
    conn.commit()
    gab = d["gabarito"]
    if salvar_gabarito:
        Path(__file__).with_name("gabarito.json").write_text(json.dumps(gab, indent=2, ensure_ascii=False, default=str),
                                                             encoding="utf-8")
    if verbose:
        print(json.dumps(gab, indent=2, ensure_ascii=False))
    return {k: gab[k] for k in ("caminhoes", "motoristas", "viagens", "abastecimentos", "multas", "manutencoes")}


if __name__ == "__main__":
    print(json.dumps(gerar()["gabarito"], indent=2, ensure_ascii=False))
