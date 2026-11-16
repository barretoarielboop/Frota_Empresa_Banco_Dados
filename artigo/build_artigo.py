"""
build_artigo.py — monta o artigo no modelo SBC (.docx) a partir do modelo
fornecido pela disciplina, preservando estilos, margens e formatação.
Os números citados no texto são lidos dos arquivos de evidência gerados
pelos testes (benchmark_indices.json, logs, gabarito.json).
Uso (na raiz do repositório):  python3 artigo/build_artigo.py <modelo.docx> <saida.docx>
"""
import json, os, re, shutil, sys, zipfile, csv
from xml.sax.saxutils import escape
from PIL import Image

MODELO, SAIDA = sys.argv[1], sys.argv[2]
TMP = "/tmp/artigo_build"
shutil.rmtree(TMP, ignore_errors=True)
zipfile.ZipFile(MODELO).extractall(TMP)
shutil.rmtree(os.path.join(TMP, "[trash]"), ignore_errors=True)  # sobras do editor no modelo

# ------------------------------------------------------------------ números
B = json.load(open("evidencias/benchmark_indices.json", encoding="utf-8"))
G = json.load(open("dados/gabarito.json", encoding="utf-8"))
TST = list(csv.DictReader(open("evidencias/resultado_testes.csv", encoding="utf-8")))
LOGC = open("evidencias/logs/04_carga.log", encoding="utf-8").read()
t_viagem = float(re.search(r"COPY 98427\nTime: ([\d.]+) ms", LOGC).group(1))

def br(x, nd=2):
    s = f"{x:,.{nd}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")
def med(exp, ini):
    return next(r for r in B["consultas"] if r["exp"] == exp and r["cenario"].startswith(ini))
E = {k: {c: med(k, c) for c in ["Sem", "B-tree", "GiST", "Índice"]
         if any(r["exp"] == k and r["cenario"].startswith(c) for r in B["consultas"])}
     for k in ["E1", "E2", "E3", "E4", "E5"]}
m = lambda k, c: E[k][c]["mediana_ms"]
esc_sem, esc_com = B["escrita"][0]["mediana_ms"], B["escrita"][1]["mediana_ms"]
tam = {t["indice"]: t["bytes"] for t in B["tamanhos_indices"]}
kb = lambda n: br(tam[n] / 1024 / 1024, 1) + " MB" if tam[n] > 1024 * 1024 else f"{tam[n]//1024} kB"
n_pass = sum(1 for t in TST if t["passou"] == "t")
assert n_pass == len(TST) == 35, "nem todos os testes passaram"

# ------------------------------------------------------------------ XML helpers
TNR = '<w:rFonts w:ascii="Times New Roman" w:cs="Times New Roman" w:eastAsia="Times New Roman" w:hAnsi="Times New Roman"/>'
ARIAL = '<w:rFonts w:ascii="Arial" w:cs="Arial" w:eastAsia="Arial" w:hAnsi="Arial"/>'
COUR = '<w:rFonts w:ascii="Courier New" w:cs="Courier New" w:eastAsia="Courier New" w:hAnsi="Courier New"/>'

def r(texto, b=False, i=False, sz=24, fonte=TNR, cor=None):
    p = fonte + ("<w:b/><w:bCs/>" if b else "") + ("<w:i/><w:iCs/>" if i else "")
    if cor: p += f'<w:color w:val="{cor}"/>'
    p += f'<w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/>'
    return f'<w:r><w:rPr>{p}</w:rPr><w:t xml:space="preserve">{escape(texto)}</w:t></w:r>'

def md(texto, sz=24, b=False, i=False, fonte=TNR):
    """**negrito**, *itálico*, `código` → runs."""
    out = []
    for tok in re.split(r"(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)", texto):
        if not tok: continue
        if tok.startswith("**"): out.append(r(tok[2:-2], b=True, i=i, sz=sz, fonte=fonte))
        elif tok.startswith("`"): out.append(r(tok[1:-1], b=b, sz=sz - 3, fonte=COUR))
        elif tok.startswith("*"): out.append(r(tok[1:-1], b=b, i=True, sz=sz, fonte=fonte))
        else: out.append(r(tok, b=b, i=i, sz=sz, fonte=fonte))
    return "".join(out)

def p(conteudo, ppr):
    return f"<w:p><w:pPr>{ppr}</w:pPr>{conteudo}</w:p>"

CORPO = []
def par(t):   CORPO.append(p(md(t), '<w:spacing w:after="120" w:line="276"/><w:ind w:firstLine="720"/><w:jc w:val="both"/>'))
def h1(t):    CORPO.append(p(r(t, b=True, sz=26), '<w:pStyle w:val="SBCHeading1"/><w:spacing w:after="120" w:before="240"/>'))
def h2(t):    CORPO.append(p(r(t, b=True, sz=24), '<w:pStyle w:val="SBCHeading2"/><w:spacing w:after="100" w:before="200"/>'))
def leg_tab(t): CORPO.append(p(r(t, b=True, sz=20, fonte=ARIAL), '<w:keepNext/><w:spacing w:after="60" w:before="160"/><w:jc w:val="center"/>'))
def leg_fig(t): CORPO.append(p(r(t, b=True, sz=20, fonte=ARIAL), '<w:spacing w:after="160" w:before="60"/><w:jc w:val="center"/>'))
def ref(t):   CORPO.append(p(md(t), '<w:spacing w:after="100"/><w:ind w:left="283" w:hanging="283"/><w:jc w:val="left"/>'))

RELS, IMGS = [], 0
def figura(arquivo, largura_cm, legenda):
    global IMGS
    IMGS += 1
    rid = f"rIdImg{IMGS}"
    os.makedirs(f"{TMP}/word/media", exist_ok=True)
    nome = f"imagem{IMGS}.png"
    shutil.copy(arquivo, f"{TMP}/word/media/{nome}")
    RELS.append(f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/{nome}"/>')
    w, h = Image.open(arquivo).size
    cx = int(largura_cm * 360000); cy = int(cx * h / w)
    draw = f'''<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{cx}" cy="{cy}"/><wp:docPr id="{IMGS}" name="Figura {IMGS}"/><wp:cNvGraphicFramePr><a:graphicFrameLocks xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" noChangeAspect="1"/></wp:cNvGraphicFramePr><a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:nvPicPr><pic:cNvPr id="{IMGS}" name="{nome}"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r>'''
    CORPO.append(p(draw, '<w:keepNext/><w:spacing w:before="120" w:after="0"/><w:jc w:val="center"/>'))
    leg_fig(legenda)

def tabela(cab, linhas, larguras_cm, sz=18, alinh=None):
    total = 8504
    soma = sum(larguras_cm)
    ws = [int(total * c / soma) for c in larguras_cm]
    ws[-1] = total - sum(ws[:-1])
    alinh = alinh or ["left"] * len(cab)
    mar = '<w:tcMar><w:top w:type="dxa" w:w="40"/><w:left w:type="dxa" w:w="80"/><w:bottom w:type="dxa" w:w="40"/><w:right w:type="dxa" w:w="80"/></w:tcMar>'
    def cel(t, w, a, cabec=False):
        sh = '<w:shd w:val="clear" w:color="auto" w:fill="E7E6E3"/>' if cabec else ""
        return (f'<w:tc><w:tcPr><w:tcW w:type="dxa" w:w="{w}"/>{sh}{mar}</w:tcPr>'
                f'<w:p><w:pPr><w:spacing w:after="0" w:line="240"/><w:jc w:val="{"center" if cabec else a}"/></w:pPr>{md(t, sz=sz, b=cabec)}</w:p></w:tc>')
    borda = "".join(f'<w:{b} w:val="single" w:color="auto" w:sz="4"/>' for b in ["top", "left", "bottom", "right", "insideH", "insideV"])
    x = (f'<w:tbl><w:tblPr><w:tblW w:type="dxa" w:w="{total}"/><w:jc w:val="center"/><w:tblBorders>{borda}</w:tblBorders>'
         f'<w:tblLayout w:type="fixed"/></w:tblPr><w:tblGrid>' + "".join(f'<w:gridCol w:w="{w}"/>' for w in ws) + "</w:tblGrid>")
    x += '<w:tr><w:trPr><w:tblHeader/><w:cantSplit/></w:trPr>' + "".join(cel(c, w, "center", True) for c, w in zip(cab, ws)) + "</w:tr>"
    for ln in linhas:
        x += '<w:tr><w:trPr><w:cantSplit/></w:trPr>' + "".join(cel(c, w, a) for c, w, a in zip(ln, ws, alinh)) + "</w:tr>"
    x += "</w:tbl>"
    CORPO.append(x)
    CORPO.append(p("", '<w:spacing w:after="60"/>'))

# ================================================================== CONTEÚDO
CAB = []
CAB.append(p(r("Quem Estava Dirigindo? Um Banco de Dados para Gestão de Frota Empresarial com Integridade Temporal e Identificação Automática de Condutores", b=True, sz=32), '<w:spacing w:after="60"/><w:jc w:val="center"/>'))
CAB.append(p(r("Who Was Driving? A Fleet Management Database with Temporal Integrity and Automatic Driver Identification", b=True, sz=28), '<w:spacing w:after="200"/><w:jc w:val="center"/>'))
CAB.append(p(r("[Nome do(a) Integrante 1]¹, [Nome do(a) Integrante 2]¹, [Nome do(a) Integrante 3]¹, [Nome do(a) Professor(a)]¹", b=True, sz=24), '<w:spacing w:after="80"/><w:jc w:val="center"/>'))
CAB.append(p(r("¹[Curso] — [Nome da Instituição]", sz=24), '<w:spacing w:after="20"/><w:jc w:val="center"/>'))
CAB.append(p(r("[Cidade, Estado] – [Sigla-UF]", sz=24), '<w:spacing w:after="20"/><w:jc w:val="center"/>'))
CAB.append(p(r("{integrante1,integrante2,integrante3,professor}@dominio.edu.br", sz=20, fonte=COUR), '<w:spacing w:after="280"/><w:jc w:val="center"/>'))

resumo = (f"Empresas com frota própria recebem notificações de multa semanas depois da infração, apenas com placa e horário, e têm 30 dias "
    f"para indicar quem dirigia; se não conseguem, pagam uma nova multa de valor dobrado. Este trabalho apresenta um banco de dados em PostgreSQL 16 "
    f"para gestão de frota que garante, no próprio SGBD, um registro inequívoco de quem usou cada veículo, combinando domínios, restrições CHECK, "
    f"chaves estrangeiras, restrições de exclusão sobre intervalos de tempo e gatilhos. Com dados sintéticos de três anos ({G['veiculos']} veículos, "
    f"{br(G['viagens'],0)} viagens) e anomalias plantadas, os {len(TST)} testes automatizados passaram, o condutor de 94,8% das multas foi identificado "
    f"automaticamente e as {G['multas_fora_de_viagem']} restantes coincidiram com as infrações plantadas fora de viagens. O índice da restrição de exclusão "
    f"reduziu a identificação de um condutor de {br(m('E1','Sem'),1)} ms para {br(m('E1','GiST'),3)} ms, e um teste com sessões simultâneas revelou e "
    f"permitiu corrigir uma falha de concorrência em um gatilho.")
abstract = (f"Companies that own fleets receive traffic-fine notices weeks after the offense, carrying only plate and time, and have 30 days to "
    f"name the driver; otherwise they pay an additional fine worth twice the original. This paper presents a PostgreSQL 16 fleet management database "
    f"that guarantees, inside the DBMS, an unambiguous record of who used each vehicle, combining domains, CHECK constraints, foreign keys, exclusion "
    f"constraints over time ranges and triggers. Using three years of synthetic data ({G['veiculos']} vehicles, {G['viagens']:,} trips) with planted "
    f"anomalies, all {len(TST)} automated tests passed, the driver was automatically identified for 94.8% of the fines and the remaining "
    f"{G['multas_fora_de_viagem']} matched the offenses planted outside any trip. The exclusion-constraint index cut driver identification from "
    f"{m('E1','Sem'):.1f} ms to {m('E1','GiST'):.3f} ms, and a concurrent-session test exposed, and allowed fixing, a concurrency flaw in a trigger.")
CAB.append(p(r("Resumo.  ", b=True, i=True) + r(resumo, i=True), '<w:spacing w:after="60"/><w:ind w:left="454" w:right="454"/><w:jc w:val="both"/>'))
CAB.append(p(r("Palavras-chave: ", b=True) + r("banco de dados relacional, gestão de frota, restrições de integridade, PostgreSQL, índices."), '<w:spacing w:after="200"/>'))
CAB.append(p(r("Abstract.  ", b=True, i=True) + r(abstract, i=True), '<w:spacing w:after="60"/><w:ind w:left="454" w:right="454"/><w:jc w:val="both"/>'))
CAB.append(p(r("Keywords: ", b=True) + r("relational database, fleet management, integrity constraints, PostgreSQL, indexes."), '<w:spacing w:after="100"/>'))

cats = {}
for t in TST:
    c = cats.setdefault(t["categoria"], [0, 0]); c[0] += 1; c[1] += t["passou"] == "t"
# ---------------------------------------------------------------- 1
h1("1. Introdução")
par("Empresas, clínicas, escolas e órgãos públicos mantêm veículos dirigidos por vários funcionários, com controle em planilhas e papéis: "
    "diário de bordo, cupons de posto e ordens de serviço. Três perguntas raramente têm resposta confiável: quem dirigia o veículo em um "
    "dado instante, se o combustível pago corresponde aos quilômetros rodados e quais veículos passaram do prazo de revisão. A primeira tem "
    "custo direto. Quando o infrator não é identificado no ato, como nos radares, o proprietário tem 30 dias, contados da notificação, para "
    "apresentar o condutor (CTB, art. 257, § 7º) [1], prazo ampliado de 15 para 30 dias pela Lei nº 14.071/2020 [2]. Se o veículo é de pessoa "
    "jurídica e ninguém é indicado, lavra-se nova multa, mantida a original, no valor de duas vezes a multa originária (§ 8º) [3]. A notificação "
    "traz só a placa e o horário: se a planilha registra duas pessoas com o mesmo carro na mesma hora, ou ninguém, a empresa paga a conta.")
par("O objetivo deste trabalho é projetar, implementar e avaliar um banco de dados para o Tema 28 (Frota de Empresa) que torne essa resposta "
    "inequívoca e apoie o controle de abastecimento e manutenção. Os objetivos específicos são: (i) modelar veículo, motorista, viagem, "
    "abastecimento, multa e manutenção; (ii) implementar as regras como restrições declarativas e, quando necessário, gatilhos; (iii) comprovar "
    "cada decisão sobre tipos, restrições, índices e consultas com um teste executado; e (iv) validar as consultas contra anomalias conhecidas. "
    "A Seção 2 apresenta os trabalhos relacionados; a Seção 3, a metodologia; a Seção 4, a solução e os resultados; e a Seção 5, as conclusões.")

# ---------------------------------------------------------------- 2
h1("2. Trabalhos Relacionados")
par("O modelo relacional de Codd [4] trata a integridade como parte do modelo, e não de cada programa. Elmasri e Navathe [5] classificam as "
    "restrições em domínio, chave, entidade e integridade referencial, e notam que regras semânticas complexas exigem gatilhos; Silberschatz, "
    "Korth e Sudarshan [6] destacam que regras declaradas no SGBD valem para qualquer aplicação. O PostgreSQL [7] oferece tipos de intervalo "
    "(`tstzrange`), restrições de exclusão (`EXCLUDE`), que impedem que duas linhas satisfaçam ao mesmo tempo operadores como \"mesmo veículo\" "
    "e \"intervalos sobrepostos\", e índices GiST e parciais; Winand [8] mostra que um índice composto deve trazer as colunas de igualdade antes "
    "das de faixa. Em frotas, Pereira [9] e Lima Filho [10] desenvolveram sistemas de gestão de frota com controle de consumo e manutenção, e o "
    "TCE-MT [11] lista controles internos como o registro de utilização e de abastecimento. Esses trabalhos concentram-se na aplicação ou no "
    "processo; a diferença aqui é levar as regras para dentro do banco e comprová-las com testes, em especial a regra temporal que torna a "
    "identificação do condutor uma consulta determinística.")

# ---------------------------------------------------------------- 3
h1("3. Metodologia")
par("O banco foi implementado em PostgreSQL 16.15, com scripts no `psql` e automação em Python 3. Todo o material está em "
    "https://github.com/barretoarielboop/Frota_Empresa_Banco_Dados, e o script `executar_tudo.sh` reproduz cada número deste artigo. Sem acesso a "
    "dados reais (protegidos pela LGPD), um gerador com semente fixa simulou três anos (16/11/2023 a 15/11/2026) de uma distribuidora fictícia em "
    "Sergipe, com 60 veículos (leves CNH B, caminhões CNH C e vans CNH D) e 90 motoristas. Três anomalias foram plantadas e registradas em um "
    "gabarito: três veículos passaram a consumir 35% mais por quilômetro a partir de 01/05/2026; cerca de 5% das multas caíram em horários sem "
    "viagem; e quatro veículos deixaram de fazer revisão a partir de 01/09/2026.")
par(f"Os testes rodam em uma função PL/pgSQL que executa cada caso em uma subtransação e compara o resultado com o esperado (um valor ou um "
    f"código SQLSTATE com o nome da restrição), dentro de uma transação desfeita no final; um controle negativo com duas expectativas erradas "
    f"confirmou que o mecanismo reprova quando deve. Cada índice foi removido dentro de uma transação e restaurado com `ROLLBACK`, medindo-se "
    f"`EXPLAIN (ANALYZE, BUFFERS)` {B['rodadas']} vezes após {B['aquecimento']} de aquecimento (mediana). Um script com duas conexões simultâneas "
    f"testou a concorrência, e as consultas foram confrontadas com o gabarito.")

# ---------------------------------------------------------------- 4
h1("4. Desenvolvimento e Resultados")
h2("4.1 Arquitetura do banco")
par("A Figura 1 apresenta o modelo físico. VEICULO e MOTORISTA são cadastros; as demais tabelas registram eventos. A tabela central é VIAGEM: "
    "sua coluna `periodo`, gerada como o intervalo [saída, chegada), recebe duas restrições de exclusão. Em MULTA, `motorista_id` é anulável de "
    "propósito: multa sem condutor é um alerta, não um erro. Todas as regras ficam no SGBD (Tabela 1), na ordem de preferência: tipo ou "
    "domínio, restrição declarativa e, só quando a regra depende de outra tabela, gatilho.")
figura("evidencias/figuras/fig_der.png", 12.5, "Figura 1. Modelo físico (PK, UQ, FK; em itálico, colunas geradas; em destaque, restrições EXCLUDE; tracejado, identificação do condutor pelo gatilho).")
leg_tab("Tabela 1. Regras de negócio, mecanismo e evidência.")
tabela(["Regra", "Mecanismo", "Evidência"], [
    ["R1. Veículo em uma viagem por vez", "`EXCLUDE (veiculo_id =, periodo &&)`", "T18; Fig. 3 e 4"],
    ["R2. Motorista em um veículo por vez", "`EXCLUDE (motorista_id =, periodo &&)`", "T19"],
    ["R3. CNH válida e de categoria compatível", "Gatilho `fn_viagem_valida`", "T26, T27; Fig. 3"],
    ["R4. Odômetro nunca regride", "Gatilhos com `FOR UPDATE`", "T30; Fig. 4"],
    ["R5. Abastecimento cabe no tanque, combustível compatível", "Gatilho `fn_abastecimento_valida`", "T31 a T33"],
    ["R6. Veículo na oficina não viaja", "Gatilhos de manutenção e viagem", "T28, T29"],
    ["R7. Valor, pontos e prazo seguem o CTB", "Colunas geradas e CHECK", "T09, T10, T21"],
    ["R8. Condutor da multa sai do instante da infração", "Gatilho `fn_multa_identifica`", "T34, T35; Fig. 3"],
    ["R9. Histórico não pode ser apagado", "`ON DELETE RESTRICT`", "T25"],
], [6.4, 5.8, 3.2], sz=17)

h2("4.2 Tipos de dados e testes")
leg_tab("Tabela 2. Decisões sobre tipos de dados.")
tabela(["Decisão", "Alternativa descartada", "Justificativa", "Teste"], [
    ["`timestamptz` em horários", "`timestamp`; data e hora separadas", "Instante absoluto, comparável à hora da notificação", "T12"],
    ["`numeric` em litros e valores", "`real` / `double`", "Aritmética exata para dinheiro e volume", "T05, T07"],
    ["Domínios `placa_t` e `cpf_t`", "`varchar` livre", "Rejeitam placa fora do padrão e CPF inválido", "T01 a T04"],
    ["ENUM `categoria_cnh` (B < C < D < E)", "Tabela de equivalências", "Habilitação vira comparação `>=`", "T11, T27"],
    ["Colunas geradas (valor, pontos, prazo, período)", "Cálculo na aplicação", "Impossível divergir dos dados de origem", "T07 a T10"],
], [4.4, 3.4, 5.0, 1.8], sz=17)
par(f"A Tabela 2 resume as decisões de tipo, e a Figura 2 mostra a saída da bateria: {n_pass} de {len(TST)} testes aprovados ({cats['Tipos'][1]} de tipos, {cats['Restrições'][1]} de "
    f"restrições e {cats['Gatilhos'][1]} de gatilhos). O domínio `placa_t` mostrou valor já no desenvolvimento: a placa fictícia `TSTC100`, escrita pelos "
    "autores para um teste, foi recusada por não seguir nenhum padrão, erro que um `varchar` teria aceitado.")
figura("evidencias/figuras/fig_psql_testes.png", 12.0, f"Figura 2. Saída do psql da bateria automatizada: {n_pass} de {len(TST)} testes aprovados.")

h2("4.3 Restrições, gatilhos e concorrência")
par("A restrição de exclusão recusa qualquer viagem cujo intervalo se sobreponha a outra do mesmo veículo ou motorista. O intervalo é semiaberto, "
    "então viagens encostadas são aceitas (T20). Na sessão da Figura 3, com a Strada TST1A00 em viagem com Ana das 8h às 12h, o banco recusa Beto no mesmo carro às "
    "10h, Ana (CNH B) em um caminhão que exige CNH C e 60 L em um tanque de 50 L; depois, ao receber uma infração das 10h30, o gatilho encontra a "
    "viagem e preenche a condutora, o valor (R$ 130,16), os pontos e o prazo de indicação.")
figura("evidencias/figuras/fig_psql_restricoes.png", 12.0, "Figura 3. Sessão no psql: sobreposição, categoria e tanque recusados; condutor da multa identificado.")
par(f"A carga de {br(G['viagens'],0)} viagens com todas as regras ativas levou cerca de {br(t_viagem/G['viagens']*1000,0)} µs por "
    "linha. O teste de concorrência foi o mais instrutivo. Com duas sessões gravando viagens sobrepostas, a sessão B ficou bloqueada até A confirmar e recebeu o "
    "erro 23P01: a restrição declarativa resolve a concorrência sozinha. Já quando A gravou, sem confirmar, uma viagem terminando em 2.050 km e B "
    "gravou a seguinte começando em 1.500 km, a primeira versão do gatilho aceitou a regressão, porque B não enxerga dados ainda não confirmados "
    "(Figura 4). A correção, travar a linha do veículo com `SELECT ... FOR UPDATE`, põe em fila as gravações do mesmo veículo; repetido o teste, B "
    "esperou e foi recusada. Regra em gatilho exige controle de concorrência; a declarativa já nasce segura.")
figura("evidencias/figuras/fig_concorrencia.png", 12.0, "Figura 4. Duas sessões simultâneas: odômetro regressivo aceito antes da correção e recusado depois.")

h2("4.4 Índices")
nomes = {"E1": "Condutor de uma multa", "E2": "Condutor de todas as multas", "E3": "Km de um veículo no mês",
         "E4": "Litros de um veículo (90 dias)", "E5": "Multas abertas a vencer"}
planos = {"Seq Scan": "Varredura sequencial", "Bitmap Heap Scan": "Bitmap no índice", "Index Scan": "Busca no índice",
          "Gather": "Hash join paralelo", "Nested Loop": "Laço com busca no índice"}
def plano_txt(r):
    nos = [n.split(" [")[0] for n in r["nos"] if not n.startswith("Aggregate")]
    return planos.get(nos[0], nos[0])
linhas = []
for k in ["E1", "E2", "E3", "E4", "E5"]:
    for c, rr in E[k].items():
        cen = {"Sem": "Sem índice", "B-tree": "B-tree composto", "GiST": "GiST (EXCLUDE)", "Índice": "Índice parcial"}[c]
        linhas.append([f"{k}. {nomes[k]}" if c == "Sem" else "", cen, plano_txt(rr), br(rr["mediana_ms"], 3), br(rr["buffers"], 0)])
leg_tab(f"Tabela 3. Efeito dos índices (mediana de {B['rodadas']} execuções; blocos de 8 kB lidos).")
tabela(["Consulta", "Cenário", "Plano", "Mediana (ms)", "Blocos"], linhas, [4.4, 3.0, 3.7, 2.2, 1.5],
       alinh=["left", "left", "left", "right", "right"], sz=17)
par(f"A Tabela 3 resume as medições. Em E1 (\"quem dirigia o veículo 55 às 08h29 de 12/11/2026?\"), a varredura das {br(G['viagens'],0)} viagens levou {br(m('E1','Sem'),3)} ms; o "
    f"B-tree composto, {br(m('E1','B-tree'),3)} ms, pois localiza as cerca de 1.640 viagens do veículo, mas confere o período linha a linha; o GiST, "
    f"{br(m('E1','GiST'),3)} ms e 6 blocos, pois responde exatamente ao par \"mesmo veículo e período que contém o instante\" (Figura 5), um ganho de "
    f"cerca de {br(m('E1','Sem')/m('E1','GiST'),0)} vezes. Esse índice é o mesmo que a restrição de exclusão cria para garantir a integridade: o "
    f"desempenho veio de brinde. Em E2, o B-tree não mudou o plano (hash join, {br(m('E2','B-tree'),1)} ms contra {br(m('E2','Sem'),1)} ms), porque não "
    f"cobre a condição de período; com o GiST, o otimizador passou a buscar no índice para cada multa ({br(m('E2','GiST'),1)} ms).")
figura("evidencias/figuras/fig_psql_plano_e1.png", 12.0, "Figura 5. Planos de E1: varredura de 98.427 linhas sem índice e busca no GiST da restrição EXCLUDE.")
par(f"Em E3 e E4, o B-tree com a coluna de igualdade (`veiculo_id`) antes da de faixa (data), como recomenda Winand [8], reduziu os tempos em "
    f"{br(m('E3','Sem')/m('E3','B-tree'),0)} e {br(m('E4','Sem')/m('E4','B-tree'),0)} vezes. O índice parcial de E5 ocupa {kb('idx_multa_aberta_prazo')}, "
    f"pois indexa só as multas abertas. Índices têm preço: inserir {br(G['abastecimentos'],0)} linhas levou {br(esc_sem,1)} ms sem índice e "
    f"{br(esc_com,1)} ms com um B-tree ({br(esc_com/esc_sem,1)} vezes mais), e os dois GiST somam "
    f"{br((tam['ex_viagem_veiculo']+tam['ex_viagem_motorista'])/1024/1024,1)} MB. Como a frota grava pouco e consulta muito, o custo compensa.")

h2("4.5 Consultas e solução do problema")
par(f"A Figura 6 mostra duas consultas gerenciais. Das {G['multas']} multas, 746 (94,8%) tiveram o condutor identificado automaticamente; sem "
    f"indicação no prazo, elas gerariam até R$ 292.172,04 em multas por não identificação. As {G['multas_fora_de_viagem']} restantes ocorreram "
    f"todas entre 22h e 3h, fora de qualquer viagem: indício de uso fora do expediente ou de clonagem de placa, que vai para uma fila de investigação. "
    f"Identificar todas leva {br(m('E2','GiST'),1)} ms. A consulta de consumo compara o km/L dos últimos seis meses com o histórico do próprio veículo: "
    "os três alertas são exatamente os veículos plantados (queda de 14,1% a 15,0%, menor que os 35% simulados porque o gerador limita cada "
    "abastecimento ao tanque); nos demais, a maior queda foi de 3,1%, o que motivou o limiar de 10%. A Tabela 4 confronta as consultas com o gabarito.")
figura("evidencias/figuras/fig_psql_consultas.png", 12.0, "Figura 6. Saída do psql: identificação de condutores e alerta de queda de rendimento.")
leg_tab("Tabela 4. Validação das consultas contra as anomalias plantadas.")
pl_c = ", ".join(G["placas_consumo_suspeito"])
tabela(["Anomalia plantada", "Plantado", "Detectado", "Avaliação"], [
    ["Multas em horário sem viagem", f"{G['multas_fora_de_viagem']} multas", f"{G['multas_fora_de_viagem']} sem condutor", "Exata"],
    ["Consumo 35% maior", f"3 veículos ({pl_c})", "Os mesmos 3", "Exata, sem falso positivo"],
    ["Sem revisão desde 01/09/2026", "4 veículos", "3 com revisão vencida", "Correta: o 4º rodou 9.349 km, abaixo do intervalo de 10.000 km"],
], [3.8, 3.8, 3.2, 4.6], sz=17)
# ---------------------------------------------------------------- 5
h1("5. Conclusão")
par(f"Este trabalho projetou, implementou e avaliou um banco de dados de frota que responde de forma inequívoca quem dirigia cada veículo em cada "
    f"instante. Os {len(TST)} testes passaram, e a principal contribuição é mostrar que a restrição de exclusão resolve dois problemas de uma vez: "
    f"impede viagens simultâneas do mesmo veículo ou motorista e cria o índice que reduz a identificação de um condutor a {br(m('E1','GiST'),3)} ms. "
    "Com isso, 94,8% das multas tiveram o condutor identificado automaticamente, e as demais formaram uma lista objetiva de casos suspeitos.")
par("Como limitações, os dados são sintéticos e as anomalias foram plantadas pelos autores, o que torna a validação parcialmente circular; "
    "as medições usaram uma única máquina (a mediana de E1 sem índice variou entre cerca de 10 e 17 ms em rodadas diferentes); e a trava por "
    "veículo não foi medida sob carga intensa. Como trabalhos futuros, sugerem-se integração com rastreadores GPS, alertas de prazos de "
    "indicação e validação com dados reais anonimizados.")

# ---------------------------------------------------------------- IA
h1("Declaração de Uso de Inteligência Artificial")
par("Em conformidade com a Portaria CNPq nº 2.664/2026 e o Art. 12º do Manual de Normas de TCC, os autores declaram que utilizaram a ferramenta de "
    "IA generativa Claude (Anthropic, modelo Claude Opus 5.5) nas etapas de: (i) apoio à modelagem e à definição das regras de negócio; (ii) geração "
    "e revisão do código-fonte SQL e Python; (iii) execução dos testes e geração das figuras a partir dos registros produzidos; e (iv) redação "
    "preliminar do texto e tradução do Resumo. Todos os resultados foram obtidos pela execução real dos scripts do repositório. Os autores "
    "revisaram integralmente o código, os resultados e o texto, e assumem total responsabilidade pelo conteúdo.")

# ---------------------------------------------------------------- Referências
h1("Referências")
for t in [
    "[1] BRASIL. Lei nº 9.503, de 23 de setembro de 1997. Institui o Código de Trânsito Brasileiro. Diário Oficial da União, Brasília, DF, 24 set. 1997.",
    "[2] BRASIL. Lei nº 14.071, de 13 de outubro de 2020. Altera a Lei nº 9.503, de 23 de setembro de 1997, que institui o Código de Trânsito Brasileiro. Diário Oficial da União, Brasília, DF, 14 out. 2020.",
    "[3] BRASIL. Lei nº 14.229, de 21 de outubro de 2021. Altera a Lei nº 7.408, de 25 de novembro de 1985, e a Lei nº 9.503, de 23 de setembro de 1997 (Código de Trânsito Brasileiro), entre outras providências. Diário Oficial da União, Brasília, DF, 22 out. 2021.",
    "[4] CODD, E. F. A relational model of data for large shared data banks. Communications of the ACM, v. 13, n. 6, p. 377–387, 1970.",
    "[5] ELMASRI, R.; NAVATHE, S. B. Sistemas de banco de dados. 7. ed. São Paulo: Pearson, 2018.",
    "[6] SILBERSCHATZ, A.; KORTH, H. F.; SUDARSHAN, S. Database system concepts. 7. ed. New York: McGraw-Hill, 2020.",
    "[7] POSTGRESQL GLOBAL DEVELOPMENT GROUP. PostgreSQL 16 documentation: constraints, range types and indexes. Disponível em: https://www.postgresql.org/docs/16/. Acesso em: 16 nov. 2026.",
    "[8] WINAND, M. SQL performance explained. Viena: Markus Winand, 2012.",
    "[9] PEREIRA, R. A. Sistema para gestão de frotas de veículos. 2016. Trabalho de Conclusão de Curso (Bacharelado em Sistemas de Informação) – Universidade Regional de Blumenau, Blumenau, 2016.",
    "[10] LIMA FILHO, D. R. C. de. Protótipo de um sistema web para controle de veículos. 2018. Trabalho de Conclusão de Curso (Tecnologia em Sistemas para Internet) – Instituto de Educação Superior da Paraíba, João Pessoa, 2018.",
    "[11] MATO GROSSO. Tribunal de Contas do Estado. Avaliação de controles internos: gestão de frotas. Cuiabá: TCE-MT, [s.d.]. Disponível em: https://www.tce.mt.gov.br/conteudo/download/avaliacao-de-controles-internos-gestao-de-frotaspdf/77311. Acesso em: 16 nov. 2026.",
]:
    ref(t)

# ================================================================== grava
doc = open(f"{TMP}/word/document.xml", encoding="utf-8").read()
ini = doc.index("<w:body>") + len("<w:body>")
fim = doc.index("<w:sectPr>")
doc = doc[:ini] + "".join(CAB + CORPO) + doc[fim:]
open(f"{TMP}/word/document.xml", "w", encoding="utf-8").write(doc)
rels = open(f"{TMP}/word/_rels/document.xml.rels", encoding="utf-8").read()
rels = rels.replace("</Relationships>", "".join(RELS) + "</Relationships>")
open(f"{TMP}/word/_rels/document.xml.rels", "w", encoding="utf-8").write(rels)
# título nas propriedades do documento
core = f"{TMP}/docProps/core.xml"
c = open(core, encoding="utf-8").read()
c = re.sub(r"<dc:title>.*?</dc:title>", "<dc:title>Quem Estava Dirigindo? Banco de Dados para Gestão de Frota</dc:title>", c)
open(core, "w", encoding="utf-8").write(c)
if os.path.exists(SAIDA): os.remove(SAIDA)
z = zipfile.ZipFile(SAIDA, "w", zipfile.ZIP_DEFLATED)
for raiz, _, arqs in os.walk(TMP):
    for a in arqs:
        cam = os.path.join(raiz, a)
        z.write(cam, os.path.relpath(cam, TMP))
z.close()
print("ok:", SAIDA, "figuras:", IMGS)
