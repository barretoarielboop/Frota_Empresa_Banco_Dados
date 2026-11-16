"""
gerar_figuras.py — transforma os logs reais do psql e o JSON do benchmark em
figuras para o artigo. As "capturas" de terminal são renderizações fiéis
(linha a linha, sem edição) dos arquivos em evidencias/logs/ e evidencias/planos/.
Uso (na raiz do repositório):  python3 evidencias/gerar_figuras.py
"""
import json, re, textwrap
from PIL import Image, ImageDraw, ImageFont
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker

OUT = "evidencias/figuras"
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
MONO_B = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

BG, FG, BAR = "#1e1f22", "#d8d8d4", "#2d2e32"
COR = dict(erro="#ff8a80", detalhe="#e6c07b", sql="#7fc1ff", ok="#8fd694", titulo="#ffffff", eco="#b8b8b2")

def classifica(l):
    if "ERROR:" in l or "REJEITADO" in l:  return COR["erro"]
    if "aceito (COMMIT)" in l:             return COR["detalhe"]
    if l.startswith(("DETAIL:", "CONTEXT:")): return COR["detalhe"]
    if "PASSOU" in l or "TOTAL" in l:       return COR["ok"]
    if l.startswith(("=== ", "-- ")):        return COR["titulo"]
    if re.match(r"^(INSERT INTO|SELECT|VALUES|  FROM|       |SET|BEGIN|ROLLBACK|  WHERE)", l): return COR["sql"]
    return FG

def terminal(linhas, arquivo, titulo, largura_max=124, tam=26):
    f, fb = ImageFont.truetype(MONO, tam), ImageFont.truetype(MONO_B, tam)
    quebradas = []
    for l in linhas:
        l = l.rstrip("\n")
        partes = textwrap.wrap(l, largura_max, drop_whitespace=False, replace_whitespace=False) or [""]
        cor = classifica(l)
        quebradas += [(p, cor) for p in partes]
    cw = f.getbbox("M")[2]
    lh = int(tam * 1.32)
    W = cw * max(len(p) for p, _ in quebradas) + 60
    H = len(quebradas) * lh + 90
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 50], fill=BAR)
    for i, c in enumerate(["#ff5f57", "#febc2e", "#28c840"]):
        d.ellipse([20 + i * 34, 15, 40 + i * 34, 35], fill=c)
    d.text((140, 12), titulo, font=ImageFont.truetype(SANS, 22), fill="#c8c8c4")
    y = 70
    for p, cor in quebradas:
        d.text((30, y), p, font=fb if cor in (COR["erro"], COR["titulo"]) else f, fill=cor)
        y += lh
    img.save(f"{OUT}/{arquivo}", dpi=(300, 300))
    print(arquivo, img.size)

def ler(p):
    return open(p, encoding="utf-8").read().splitlines()

# ---------- S1: sessão demonstrativa (do 1º INSERT em viagem até o fim)
L = ler("evidencias/logs/06_demo.log")
i0 = next(i for i, l in enumerate(L) if l.startswith("INSERT INTO viagem"))
L = [l.replace("psql:testes/06_demo_restricoes.sql:", "psql:linha ") for l in L[i0:]]
terminal(L, "fig_psql_restricoes.png", "psql — frota_db  ·  testes/06_demo_restricoes.sql", largura_max=118)

# ---------- S2: resultado da bateria de testes
L = ler("evidencias/logs/05_testes.log")
i0 = next(i for i, l in enumerate(L) if l.lstrip().startswith("id "))
L = [l for l in L[i0:] if l.strip() and not l.startswith(("ROLLBACK", "COPY"))]
terminal(L, "fig_psql_testes.png", "psql — frota_db  ·  testes/05_testes.sql (35 testes)", largura_max=124)

# ---------- S3: planos de execução E1 sem índice x GiST
def plano(arq):
    return [l for l in ler(arq) if l.strip()]
L = plano("evidencias/planos/E1_sem.txt") + ["", ""] + plano("evidencias/planos/E1_gist.txt")
terminal(L, "fig_psql_plano_e1.png", "psql — frota_db  ·  EXPLAIN (ANALYZE, BUFFERS)  ·  experimento E1", largura_max=110)

# ---------- S4: consultas C2 e C5
L = ler("evidencias/logs/08_consultas.log")
def bloco(tag, prox):
    a = next(i for i, l in enumerate(L) if l.startswith(f"=== {tag}."))
    b = next(i for i, l in enumerate(L) if l.startswith(f"=== {prox}."))
    return [l for l in L[a:b] if l.strip()]
terminal(bloco("C2", "C3") + [""] + bloco("C5", "C6"), "fig_psql_consultas.png",
         "psql — frota_db  ·  sql/08_consultas.sql", largura_max=118)

# ---------- S5: carga com gatilhos ativos
L = [l for l in ler("evidencias/logs/04_carga.log") if l.strip() and not l.startswith(("SET", "Timing", "ANALYZE"))]
terminal(L, "fig_psql_carga.png", "psql — frota_db  ·  sql/04_carga.sql", largura_max=80)

# ---------- Gráfico do benchmark (escala log, barras horizontais agrupadas)
B = json.load(open("evidencias/benchmark_indices.json", encoding="utf-8"))
cores = {"Sem índice": "#8f8d87", "B-tree": "#2a78d6", "GiST": "#eb6834", "Índice": "#1baf7a"}
rotulos_exp = {"E1": "E1  Condutor de 1 multa", "E2": "E2  Condutor de todas as multas",
               "E3": "E3  Km de 1 veículo no mês", "E4": "E4  Litros de 1 veículo (90 dias)",
               "E5": "E5  Multas abertas a vencer"}
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9})
fig, ax = plt.subplots(figsize=(7.2, 4.4), dpi=300)
y, ticks, tick_lbl, vistos = 0, [], [], set()
for e in ["E1", "E2", "E3", "E4", "E5"]:
    rs = [r for r in B["consultas"] if r["exp"] == e]
    ys = []
    for r in rs:
        chave = r["cenario"].split(" ")[0]
        lab = {"Sem": "Sem índice", "B-tree": "B-tree composto", "GiST": "GiST (restrição EXCLUDE)",
               "Índice": "Índice parcial"}[chave if chave != "Sem" else "Sem"]
        cor = cores["Sem índice" if chave == "Sem" else chave]
        ax.barh(y, r["mediana_ms"], height=0.78, color=cor, edgecolor="white", linewidth=1,
                label=None if lab in vistos else lab)
        vistos.add(lab)
        v = r["mediana_ms"]
        ax.text(v * 1.12, y, f"{v:,.3f} ms".replace(",", "X").replace(".", ",").replace("X", "."),
                va="center", fontsize=7.5, color="#2b2b2b")
        ys.append(y); y += 1
    ticks.append(sum(ys) / len(ys)); tick_lbl.append(rotulos_exp[e]); y += 0.8
ax.set_xscale("log")
ax.set_yticks(ticks, tick_lbl)
ax.invert_yaxis()
ax.set_xlim(0.003, 600)
ax.set_xticks([0.01, 0.1, 1, 10, 100], ["0,01", "0,1", "1", "10", "100"])
ax.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
ax.set_xlabel("Tempo de execução — mediana de 15 execuções (ms, escala logarítmica)")
for s in ["top", "right"]:
    ax.spines[s].set_visible(False)
ax.spines["left"].set_color("#9a9893"); ax.spines["bottom"].set_color("#9a9893")
ax.grid(axis="x", color="#e4e3df", linewidth=0.6); ax.set_axisbelow(True)
ax.tick_params(axis="y", length=0)
ax.legend(loc="lower right", frameon=False, fontsize=8)
fig.tight_layout()
fig.savefig(f"{OUT}/fig_benchmark.png")
print("fig_benchmark.png")

# ---------- S6: concorrência antes x depois da correção do gatilho
def c2(arq):
    L = ler(arq)
    a = next(i for i, l in enumerate(L) if l.startswith("=== C2"))
    b = next(i for i, l in enumerate(L) if l.startswith("Viagens gravadas"))
    return [l for l in L[a:b] if l.strip()]
L = (["-- ANTES: gatilho lê o odômetro sem travar o veículo"] + c2("evidencias/logs/09_concorrencia_antes_correcao.log")
     + ["", "-- DEPOIS: gatilho usa SELECT ... FROM veiculo ... FOR UPDATE"] + c2("evidencias/logs/09_concorrencia.log"))
terminal(L, "fig_concorrencia.png", "python3 testes/09_concorrencia.py  ·  duas sessões simultâneas", largura_max=112)
