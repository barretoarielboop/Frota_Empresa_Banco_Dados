"""
Gerador de dados sintéticos — Tema 28: Frota de Empresa.

Simula 3 anos de operação (16/11/2023 a 15/11/2026) de uma distribuidora
fictícia em Sergipe com 60 veículos e 90 motoristas. Os dados respeitam
todas as regras do banco (sem sobreposição de viagens, odômetro crescente,
CNH compatível, tanque não excedido) e incluem ANOMALIAS PLANTADAS de
propósito, registradas em gabarito.json, para validar as consultas:
  * 3 veículos com consumo ~35% acima do normal (suspeita de desvio);
  * ~5% das multas em horários sem viagem registrada (uso indevido);
  * 4 veículos sem revisão preventiva desde set/2026 (revisão vencida).

Uso:  python3 gerar_dados.py <pasta_saida>
"""
import csv, json, random, sys
from datetime import date, datetime, timedelta, timezone

random.seed(28)  # tema 28 — resultado reprodutível
OUT = sys.argv[1] if len(sys.argv) > 1 else "."
TZ = timezone(timedelta(hours=-3))
INICIO, FIM = date(2023, 11, 16), date(2026, 11, 15)
HOJE = date(2026, 11, 16)

def ts(d: datetime) -> str:
    return d.strftime("%Y-%m-%d %H:%M:%S-03")

# --------------------------------------------------------------- CPF
def gera_cpf() -> str:
    while True:
        n = [random.randint(0, 9) for _ in range(9)]
        if len(set(n)) > 1:
            break
    for k in (10, 11):
        s = sum(d * w for d, w in zip(n, range(k, 1, -1)))
        dv = (s * 10) % 11
        n.append(0 if dv == 10 else dv)
    return "".join(map(str, n))

# --------------------------------------------------------------- VEÍCULOS
LETRAS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
def gera_placa(i):
    pref = random.choice(["QK", "QM", "RI", "SG", "TJ"])
    return f"{pref}{LETRAS[i % 26]}{random.randint(0,9)}{random.choice(LETRAS)}{random.randint(10,99)}"

MODELOS = [  # (marca, modelo, motorização, tanque, cat, intervalo, km/L base, dist_min, dist_max, qtd)
    ("Fiat", "Strada Endurance 1.3", "flex",   55.0, "B", 10000, 11.5, 15, 140, 20),
    ("Volkswagen", "Saveiro Robust 1.6", "flex", 55.0, "B", 10000, 10.8, 15, 140, 10),
    ("Renault", "Kwid Zen 1.0", "flex",        38.0, "B", 10000, 13.5, 10, 90, 6),
    ("Mercedes-Benz", "Accelo 1017", "diesel", 150.0, "C", 20000, 5.2, 40, 260, 10),
    ("Volkswagen", "Delivery 9.170", "diesel", 150.0, "C", 20000, 5.6, 40, 260, 8),
    ("Mercedes-Benz", "Sprinter 416 Van", "diesel", 75.0, "D", 20000, 8.4, 30, 220, 6),
]
veiculos, placas = [], set()
vid = 0
for marca, modelo, comb, tanque, cat, intv, kml, dmin, dmax, qtd in MODELOS:
    for _ in range(qtd):
        vid += 1
        p = gera_placa(vid)
        while p in placas:
            p = gera_placa(vid + random.randint(1, 99))
        placas.add(p)
        veiculos.append(dict(
            id=vid, placa=p, renavam=f"{random.randint(10**10, 10**11-1)}",
            marca=marca, modelo=modelo, ano=random.randint(2019, 2023), comb=comb,
            tanque=tanque, cat=cat, intervalo=intv, kml=kml * random.uniform(0.95, 1.05),
            dmin=dmin, dmax=dmax, km=random.randint(5000, 60000),
            aquis=date(2023, random.randint(1, 10), random.randint(1, 28))))

SUSPEITOS = random.sample([v["id"] for v in veiculos], 3)     # consumo inflado
SEM_REVISAO = random.sample([v["id"] for v in veiculos if v["id"] not in SUSPEITOS], 4)

# --------------------------------------------------------------- MOTORISTAS
NOMES = ["Ana", "Bruno", "Carla", "Diego", "Elaine", "Fábio", "Gabriela", "Heitor",
         "Isabela", "João", "Karina", "Lucas", "Mariana", "Nelson", "Olívia", "Paulo",
         "Rafaela", "Sérgio", "Tatiane", "Ulisses", "Vanessa", "Wagner", "Yasmin", "Zeca",
         "Adriano", "Bianca", "Cícero", "Débora", "Edson", "Fernanda"]
SOBRENOMES = ["Santos", "Oliveira", "Souza", "Lima", "Costa", "Almeida", "Barreto",
              "Menezes", "Prado", "Rocha", "Teles", "Andrade", "Sobral", "Machado", "Dantas"]
motoristas = []
cats = ["B"] * 45 + ["C"] * 30 + ["D"] * 10 + ["E"] * 5
for i, c in enumerate(cats, start=1):
    motoristas.append(dict(
        id=i, nome=f"{random.choice(NOMES)} {random.choice(SOBRENOMES)} {random.choice(SOBRENOMES)}",
        cpf=gera_cpf(), cnh=f"{random.randint(10**10, 10**11-1)}", cat=c,
        validade=date(2027, 1, 1) + timedelta(days=random.randint(0, 1500)),
        admissao=date(2018, 1, 1) + timedelta(days=random.randint(0, 2000))))
ORDEM_CAT = {"B": 0, "C": 1, "D": 2, "E": 3}

# --------------------------------------------------------------- SIMULAÇÃO
CIDADES = ["Aracaju", "N. Sra. do Socorro", "São Cristóvão", "Itabaiana", "Lagarto",
           "Estância", "Propriá", "Tobias Barreto", "Simão Dias", "Barra dos Coqueiros",
           "Laranjeiras", "Nossa Senhora da Glória", "Capela", "Boquim"]
POSTOS = ["Posto Atalaia", "Posto Treze de Julho", "Posto BR-235 Itabaiana",
          "Posto Lagarto Centro", "Posto BR-101 Estância", "Posto Socorro"]
viagens, abastecimentos, manutencoes = [], [], []
uso_por_veiculo = {v["id"]: [] for v in veiculos}  # (inicio, fim, motorista)
estado = {v["id"]: dict(km=v["km"], km_prev=v["km"] - random.randint(0, v["intervalo"] // 2),
                        tanque_km=0.0, oficina_ate=None) for v in veiculos}

def preco(comb, d):
    base = {"gasolina": 5.89, "etanol": 3.99, "diesel": 6.05}[comb]
    meses = (d.year - 2023) * 12 + d.month
    return round(base * (1 + 0.004 * meses) * random.uniform(0.97, 1.03), 3)

dia = INICIO
while dia <= FIM:
    wd = dia.weekday()
    livres = list(motoristas)
    random.shuffle(livres)
    ocupados = set()
    # veículos que exigem categoria maior escolhem motorista primeiro
    for v in sorted(veiculos, key=lambda x: -ORDEM_CAT[x["cat"]]):
        st = estado[v["id"]]
        if st["oficina_ate"] and dia <= st["oficina_ate"]:
            continue
        # revisão preventiva vencida → 1 dia de oficina (exceto veículos "esquecidos")
        esquecido = v["id"] in SEM_REVISAO and dia >= date(2026, 9, 1)
        if st["km"] - st["km_prev"] >= v["intervalo"] and not esquecido and wd < 5:
            manutencoes.append(dict(v=v["id"], tipo="preventiva", ent=dia, sai=dia, km=st["km"],
                                    desc=f"Revisão de {v['intervalo']//1000} mil km: óleo, filtros e freios",
                                    oficina="Oficina Autorizada " + v["marca"],
                                    custo=round(random.uniform(450, 900) * (2.4 if v["cat"] != "B" else 1), 2)))
            st["km_prev"] = st["km"]
            continue
        if random.random() < 0.0035 and wd < 5:  # corretiva
            dur = random.randint(1, 4)
            sai = dia + timedelta(days=dur - 1)
            aberta = sai >= FIM
            manutencoes.append(dict(v=v["id"], tipo="corretiva", ent=dia, sai=None if aberta else sai,
                                    km=st["km"], desc=random.choice(["Troca de embreagem", "Reparo elétrico",
                                    "Substituição de pneus", "Reparo na suspensão", "Troca de bateria",
                                    "Reparo no sistema de arrefecimento"]),
                                    oficina=random.choice(["Mecânica Central SE", "Auto Center Siqueira Campos",
                                                           "Oficina Bom Jesus"]),
                                    custo=round(random.uniform(300, 4500), 2)))
            st["oficina_ate"] = FIM + timedelta(days=30) if aberta else sai
            continue
        p_opera = 0.92 if wd < 5 else (0.25 if wd == 5 else 0.0)
        if random.random() > p_opera:
            continue
        cand = [m for m in livres if m["id"] not in ocupados and ORDEM_CAT[m["cat"]] >= ORDEM_CAT[v["cat"]]]
        if not cand:
            continue
        # preferir motorista de menor categoria suficiente (não desperdiça categoria E)
        cand.sort(key=lambda m: ORDEM_CAT[m["cat"]])
        mot = cand[0]
        ocupados.add(mot["id"])
        t = datetime(dia.year, dia.month, dia.day, random.randint(6, 8), random.choice([0, 15, 30, 45]), tzinfo=TZ)
        fim_dia = datetime(dia.year, dia.month, dia.day, 19, 30, tzinfo=TZ)
        n_viagens = random.randint(1, 4) if wd < 5 else 1
        local = "Aracaju"
        for _ in range(n_viagens):
            dist = random.randint(v["dmin"], v["dmax"])
            dur = timedelta(minutes=int(dist / random.uniform(38, 58) * 60) + random.randint(10, 40))
            if t + dur > fim_dia:
                break
            destino = random.choice([c for c in CIDADES if c != local])
            km_s = st["km"]
            st["km"] += dist
            viagens.append(dict(v=v["id"], m=mot["id"], saida=t, chegada=t + dur,
                                km_s=km_s, km_c=st["km"], orig=local, dest=destino))
            uso_por_veiculo[v["id"]].append((t, t + dur, mot["id"]))
            local = destino
            # combustível consumido
            st["tanque_km"] += dist
            autonomia = v["tanque"] * v["kml"]
            t = t + dur
            if st["tanque_km"] > autonomia * random.uniform(0.6, 0.8):
                kml_real = v["kml"] * random.uniform(0.9, 1.1)
                if v["id"] in SUSPEITOS and dia >= date(2026, 5, 1):
                    kml_real /= 1.35   # anomalia plantada: ~35% mais litros por km
                litros = min(round(st["tanque_km"] / kml_real, 2), v["tanque"])
                comb = ("gasolina" if random.random() < 0.6 else "etanol") if v["comb"] == "flex" else v["comb"]
                if comb == "etanol":
                    litros = min(round(litros * 1.25, 2), v["tanque"])
                ah = t + timedelta(minutes=random.randint(3, 12))
                abastecimentos.append(dict(v=v["id"], m=mot["id"], dh=ah, comb=comb, litros=litros,
                                           preco=preco(comb, dia), km=st["km"], posto=random.choice(POSTOS)))
                st["tanque_km"] = 0.0
                t = ah + timedelta(minutes=10)
            t = t + timedelta(minutes=random.randint(15, 80))
    dia += timedelta(days=1)

# --------------------------------------------------------------- MULTAS
INFRACOES = [  # (enquadramento, descrição, gravidade, fator, peso)
    ("CTB art. 218, I",  "Velocidade superior à máxima em até 20%",       "media", 1, 45),
    ("CTB art. 218, II", "Velocidade superior à máxima entre 20% e 50%",  "grave", 1, 15),
    ("CTB art. 218, III","Velocidade superior à máxima em mais de 50%",   "gravissima", 3, 3),
    ("CTB art. 208",     "Avançar o sinal vermelho do semáforo",          "gravissima", 1, 10),
    ("CTB art. 252, par. único", "Dirigir segurando telefone celular",  "gravissima", 1, 10),
    ("CTB art. 167",     "Deixar de usar o cinto de segurança",           "grave", 1, 7),
    ("CTB art. 232",     "Conduzir sem documento de porte obrigatório",   "leve", 1, 10),
]
pesos = [i[4] for i in INFRACOES]
multas, fora_de_viagem = [], 0
n_multas = int(len(viagens) * 0.008)
for k in range(n_multas):
    enq, desc, grav, fator, _ = random.choices(INFRACOES, weights=pesos)[0]
    if random.random() < 0.05:   # anomalia: infração em horário sem viagem (noite/fim de semana)
        v = random.choice(veiculos)
        while True:
            d = INICIO + timedelta(days=random.randint(0, (FIM - INICIO).days - 1))
            instante = datetime(d.year, d.month, d.day, random.choice([22, 23, 0, 1, 2]), random.randint(0, 59), tzinfo=TZ)
            if not any(a <= instante < b for a, b, _ in uso_por_veiculo[v["id"]]):
                break
        fora_de_viagem += 1
        vgid = v["id"]
    else:
        vg = random.choice(viagens)
        vgid = vg["v"]
        seg = (vg["chegada"] - vg["saida"]).total_seconds()
        instante = vg["saida"] + timedelta(seconds=random.randint(60, int(seg) - 60))
    d_inf = instante.date()
    notif = d_inf + timedelta(days=random.randint(8, 30))
    if notif + timedelta(days=30) < HOJE:
        situ = random.choices(["paga", "recorrida"], weights=[92, 8])[0]
    else:
        situ = "aberta"
    multas.append(dict(auto=f"SE{d_inf:%y}{k+1:07d}", v=vgid, dh=instante, enq=enq, desc=desc,
                       grav=grav, fator=fator, notif=notif, situ=situ))
multas.sort(key=lambda x: x["dh"])

# --------------------------------------------------------------- SAÍDA CSV
def w(nome, cab, linhas):
    with open(f"{OUT}/{nome}.csv", "w", newline="", encoding="utf-8") as f:
        cw = csv.writer(f)
        cw.writerow(cab)
        cw.writerows(linhas)

w("veiculo", ["placa", "renavam", "marca", "modelo", "ano_fabricacao", "combustivel", "capacidade_tanque",
              "categoria_exigida", "intervalo_revisao_km", "data_aquisicao"],
  [[v["placa"], v["renavam"], v["marca"], v["modelo"], v["ano"], v["comb"], v["tanque"], v["cat"],
    v["intervalo"], v["aquis"]] for v in veiculos])
w("motorista", ["nome", "cpf", "cnh_numero", "cnh_categoria", "cnh_validade", "data_admissao"],
  [[m["nome"], m["cpf"], m["cnh"], m["cat"], m["validade"], m["admissao"]] for m in motoristas])
viagens.sort(key=lambda x: x["saida"])
w("viagem", ["veiculo_id", "motorista_id", "saida", "chegada", "km_saida", "km_chegada", "origem", "destino"],
  [[x["v"], x["m"], ts(x["saida"]), ts(x["chegada"]), x["km_s"], x["km_c"], x["orig"], x["dest"]] for x in viagens])
abastecimentos.sort(key=lambda x: x["dh"])
w("abastecimento", ["veiculo_id", "motorista_id", "data_hora", "combustivel", "litros", "preco_litro",
                    "km_odometro", "posto"],
  [[a["v"], a["m"], ts(a["dh"]), a["comb"], a["litros"], a["preco"], a["km"], a["posto"]] for a in abastecimentos])
w("multa", ["auto_infracao", "veiculo_id", "data_hora_infracao", "enquadramento", "descricao", "gravidade",
            "fator", "data_notificacao", "situacao"],
  [[x["auto"], x["v"], ts(x["dh"]), x["enq"], x["desc"], x["grav"], x["fator"], x["notif"], x["situ"]] for x in multas])
manutencoes.sort(key=lambda x: x["ent"])
w("manutencao", ["veiculo_id", "tipo", "data_entrada", "data_saida", "km_veiculo", "descricao", "oficina", "custo"],
  [[x["v"], x["tipo"], x["ent"], x["sai"] or "", x["km"], x["desc"], x["oficina"], x["custo"]] for x in manutencoes])

gab = dict(veiculos=len(veiculos), motoristas=len(motoristas), viagens=len(viagens),
           abastecimentos=len(abastecimentos), multas=len(multas), manutencoes=len(manutencoes),
           multas_fora_de_viagem=fora_de_viagem,
           placas_consumo_suspeito=sorted(veiculos[i - 1]["placa"] for i in SUSPEITOS),
           placas_sem_revisao=sorted(veiculos[i - 1]["placa"] for i in SEM_REVISAO))
json.dump(gab, open(f"{OUT}/gabarito.json", "w"), indent=2, ensure_ascii=False)
print(json.dumps(gab, indent=2, ensure_ascii=False))
