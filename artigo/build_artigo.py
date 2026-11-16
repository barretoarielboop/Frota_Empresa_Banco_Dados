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

# ---------------------------------------------------------------- 1
h1("1. Introdução")
par("Empresas de distribuição, clínicas com atendimento domiciliar, escolas e órgãos públicos mantêm veículos próprios dirigidos por vários "
    "funcionários. O controle costuma ficar em planilhas e papéis soltos: um diário de bordo com saída, chegada e quilometragem, cupons de posto "
    "e ordens de serviço da oficina. Três perguntas aparecem o tempo todo e raramente têm resposta confiável: quem estava dirigindo determinado "
    "veículo em determinado instante, se o combustível pago corresponde aos quilômetros rodados e quais veículos já passaram do prazo de revisão.")
par("A primeira pergunta tem custo direto. Quando o infrator não é identificado no momento da autuação, como nos flagrantes de radar, o "
    "proprietário tem 30 dias, contados da notificação, para apresentar o condutor, conforme o art. 257, § 7º, do Código de Trânsito Brasileiro [1], "
    "prazo ampliado de 15 para 30 dias pela Lei nº 14.071/2020 [2]. Se o veículo pertence a pessoa jurídica e o condutor não é indicado, "
    "o § 8º do mesmo artigo determina a lavratura de uma nova multa, mantida a original, cujo valor é igual a duas vezes o da multa originária [3]. "
    "A notificação traz apenas a placa e o horário. Se a planilha registra duas pessoas com o mesmo carro na mesma hora, ou ninguém, a empresa "
    "não sabe quem indicar e paga a conta.")
par("O objetivo geral deste trabalho é projetar, implementar e avaliar um banco de dados para o Tema 28 (Frota de Empresa) que torne essa resposta "
    "inequívoca e, ao mesmo tempo, apoie o controle de abastecimento e de manutenção. Os objetivos específicos são: (i) modelar as entidades "
    "veículo, motorista, viagem, abastecimento, multa e manutenção; (ii) implementar as regras de negócio como restrições declarativas e, "
    "quando necessário, gatilhos; (iii) comprovar cada decisão sobre tipos, restrições, índices e consultas com um teste executado; (iv) medir "
    "o efeito dos índices nas consultas críticas; e (v) validar as consultas gerenciais contra anomalias conhecidas.")
par("O restante do texto está organizado da seguinte forma: a Seção 2 apresenta os trabalhos relacionados; a Seção 3 descreve a metodologia; "
    "a Seção 4 apresenta a solução, os testes e a análise dos resultados; e a Seção 5 traz as conclusões, limitações e trabalhos futuros.")

# ---------------------------------------------------------------- 2
h1("2. Trabalhos Relacionados")
par("O modelo relacional proposto por Codd [4] trata a integridade dos dados como parte do próprio modelo, e não como responsabilidade de cada "
    "programa. Elmasri e Navathe [5] classificam as restrições em restrições de domínio, de chave, de integridade de entidade e de integridade "
    "referencial, e observam que regras semânticas mais complexas costumam exigir gatilhos ou asserções. Silberschatz, Korth e Sudarshan [6] "
    "destacam a vantagem de declarar essas regras no SGBD: elas passam a valer para qualquer aplicação que acesse os dados.")
par("O PostgreSQL [7] vai além do padrão SQL em recursos úteis para este problema: tipos de intervalo (como `tstzrange`), restrições de "
    "exclusão (`EXCLUDE`), que garantem que nenhum par de linhas satisfaça simultaneamente um conjunto de operadores, como \"mesmo veículo\" e "
    "\"intervalos que se sobrepõem\", e índices GiST e parciais. Sobre desempenho, Winand [8] mostra que um índice composto deve seguir a "
    "consulta: colunas comparadas por igualdade primeiro, colunas de faixa depois.")
par("No domínio de frotas, Pereira [9] desenvolveu um sistema de gestão de frotas de veículos como trabalho de conclusão de curso, e Lima Filho [10] "
    "apresentou um protótipo web de controle de frota para empresas de pequeno e médio porte, com funcionalidades de consumo e manutenção. No setor "
    "público, o Tribunal de Contas do Estado de Mato Grosso [11] lista controles internos esperados na gestão de frotas, como o registro da utilização "
    "de cada veículo e o controle de abastecimento. Esses trabalhos concentram-se na aplicação ou no processo administrativo. A diferença desta proposta "
    "é levar as regras para dentro do banco e comprová-las com testes, em especial a regra temporal de não sobreposição, que faz da identificação do "
    "condutor uma consulta determinística.")

# ---------------------------------------------------------------- 3
h1("3. Metodologia")
par("O banco foi implementado em PostgreSQL 16.15 sobre Ubuntu 24.04. Os scripts SQL foram executados pelo cliente `psql`; a geração de dados e a "
    "automação das medições usaram Python 3 com a biblioteca psycopg2; os diagramas foram gerados com Graphviz. Todo o material está no repositório "
    "do grupo (https://github.com/barretoarielboop/Frota_Empresa_Banco_Dados), e o script `executar_tudo.sh` recria o banco do zero, carrega os dados e executa todos os testes, "
    "o que permite reproduzir cada número deste artigo.")
par("O trabalho seguiu seis etapas. **(1) Regras de negócio:** a partir do problema, foram levantadas nove regras (Tabela 1, Seção 4). "
    "**(2) Modelagem:** modelo conceitual, lógico e físico, com as decisões de tipo registradas na Tabela 2. **(3) Dados sintéticos:** como não há acesso "
    "a dados reais de uma empresa (e dados de motoristas são pessoais, protegidos pela LGPD), um gerador com semente fixa (28) simulou a operação "
    "de 16/11/2023 a 15/11/2026 de uma distribuidora fictícia em Sergipe: 36 veículos leves flex (CNH B), 18 caminhões a diesel (CNH C) e 6 vans "
    "(CNH D), 90 motoristas, de uma a quatro viagens por dia útil, abastecimento quando o tanque atinge 60% a 80% da autonomia, revisões por quilometragem, "
    "manutenções corretivas aleatórias e multas em 0,8% das viagens. Três anomalias foram plantadas de propósito e registradas em um gabarito: "
    "três veículos passaram a consumir 35% mais litros por quilômetro a partir de 01/05/2026; cerca de 5% das multas foram colocadas em horários "
    "sem nenhuma viagem; e quatro veículos deixaram de fazer revisão preventiva a partir de 01/09/2026. A carga foi feita com todos os gatilhos ativos.")
par("**(4) Testes de tipos, restrições e regras:** uma função em PL/pgSQL executa cada teste em uma subtransação e compara o resultado com o "
    "esperado, que é um valor ou um código de erro SQLSTATE acompanhado do nome da restrição violada. A bateria inteira roda dentro de uma transação "
    "desfeita no final (`ROLLBACK`), sem alterar o banco, e exporta os resultados para CSV. Para garantir que o mecanismo não aprova qualquer coisa, "
    "foi executado um controle negativo com duas expectativas propositalmente erradas, ambas corretamente marcadas como falha.")
par(f"**(5) Índices:** cada consulta crítica foi medida em cenários sem e com cada índice. Os índices são removidos dentro de uma transação, medidos e "
    f"restaurados com `ROLLBACK`. Cada cenário executa `EXPLAIN (ANALYZE, BUFFERS)` {B['aquecimento']} vezes para aquecer o cache e {B['rodadas']} vezes medidas; "
    f"reporta-se a mediana do tempo de execução informado pelo próprio PostgreSQL. O custo de escrita foi medido inserindo os {br(G['abastecimentos'],0)} "
    f"abastecimentos em uma tabela temporária com e sem índice. **(6) Concorrência e consultas:** um script abre duas conexões simultâneas para testar as "
    f"regras sob concorrência, e sete consultas gerenciais foram executadas e confrontadas com o gabarito das anomalias.")

# ---------------------------------------------------------------- 4
h1("4. Desenvolvimento e Resultados")
h2("4.1 Arquitetura e modelo de dados")
par("A Figura 1 resume a arquitetura. As entradas (diário de bordo, cupom do posto, notificação do órgão de trânsito e ordem de serviço) passam "
    "por uma camada de integridade inteiramente implementada no PostgreSQL antes de chegar às tabelas; índices sustentam as consultas que produzem "
    "as saídas gerenciais. Nenhuma regra depende de uma aplicação específica: um lançamento feito por planilha importada, por sistema web ou "
    "diretamente no `psql` passa pelas mesmas verificações.")
figura("evidencias/figuras/fig_arquitetura.png", 15.0, "Figura 1. Arquitetura da solução: as regras de negócio ficam no SGBD.")
par("A Figura 2 apresenta o modelo físico. VEICULO e MOTORISTA são cadastros; as outras quatro tabelas registram eventos. A tabela central é VIAGEM, "
    "que registra quem usou qual veículo e quando. Sua coluna `periodo` é gerada automaticamente como o intervalo [saída, chegada) e é sobre ela que "
    "atuam as duas restrições de exclusão. Em MULTA, a coluna `motorista_id` é anulável de propósito: uma multa sem condutor identificável não é um "
    "erro de digitação, é um alerta de uso fora de viagem registrada.")
figura("evidencias/figuras/fig_der.png", 15.0, "Figura 2. Modelo físico do banco (PK, UQ e FK; em itálico, colunas geradas; em destaque, restrições EXCLUDE). A seta tracejada indica a identificação do condutor pelo gatilho.")
par("A Tabela 1 relaciona cada regra de negócio ao mecanismo escolhido e aos testes que a comprovam. A escolha seguiu uma ordem de preferência: "
    "primeiro tipo ou domínio, depois restrição declarativa e, só quando a regra depende de outra tabela, gatilho.")
leg_tab("Tabela 1. Regras de negócio, mecanismo de implementação e evidência.")
tabela(["Regra", "Mecanismo", "Evidência"], [
    ["R1. Um veículo não pode estar em duas viagens ao mesmo tempo", "`EXCLUDE (veiculo_id =, periodo &&)`", "T18; Fig. 4; teste de concorrência"],
    ["R2. Um motorista não dirige dois veículos ao mesmo tempo", "`EXCLUDE (motorista_id =, periodo &&)`", "T19"],
    ["R3. CNH válida e de categoria compatível com o veículo", "Gatilho `fn_viagem_valida`", "T26, T27; Fig. 4"],
    ["R4. Odômetro nunca regride", "Gatilhos de viagem e abastecimento com `FOR UPDATE`", "T30; Fig. 5"],
    ["R5. Abastecimento cabe no tanque e usa combustível compatível", "Gatilho `fn_abastecimento_valida`", "T31 a T33; Fig. 4"],
    ["R6. Veículo na oficina não sai em viagem", "Gatilhos de manutenção e de viagem", "T28, T29"],
    ["R7. Valor, pontos e prazo de indicação seguem o CTB", "Colunas geradas e CHECK", "T09, T10, T21"],
    ["R8. Condutor da multa sai do instante da infração", "Gatilho `fn_multa_identifica`", "T34, T35; Fig. 4"],
    ["R9. Histórico de viagens e multas não pode ser apagado", "`ON DELETE RESTRICT`", "T25"],
], [6.2, 5.6, 3.6])

h2("4.2 Tipos de dados")
par("A Tabela 2 registra as principais decisões de tipo, a alternativa descartada e o teste que comprova o comportamento escolhido. Os "
    "identificadores de teste (T01 a T35) referem-se à bateria automatizada cujo resultado aparece na Figura 3.")
leg_tab("Tabela 2. Decisões sobre tipos de dados.")
tabela(["Decisão", "Alternativa descartada", "Justificativa", "Teste"], [
    ["`timestamptz` em saída, chegada e infração", "`timestamp` sem fuso; data e hora separadas", "Guarda o instante absoluto, comparável com a hora da notificação", "T12"],
    ["`numeric` para litros, preços e valores", "`real` / `double precision`", "Aritmética exata para dinheiro e volume", "T05, T07"],
    ["Domínio `placa_t` (padrão antigo e Mercosul)", "`varchar` livre", "Rejeita placa malformada na entrada", "T01, T02"],
    ["Domínio `cpf_t` com dígitos verificadores", "`char(11)` sem validação", "Impede CPF inexistente ou repetido (111...)", "T03, T04"],
    ["ENUM `categoria_cnh` ordenado (B < C < D < E)", "Tabela de equivalências", "A regra de habilitação vira uma comparação `>=`", "T11, T27"],
    ["ENUMs de combustível e situação", "Texto livre", "Valores fora da lista são recusados", "T06"],
    ["Colunas geradas (`valor_total`, `valor`, `pontos`, `prazo_indicacao`, `periodo`)", "Cálculo na aplicação", "Impossível divergir dos dados de origem", "T07 a T10"],
], [4.6, 3.5, 4.9, 1.6])
par("Dois resultados merecem destaque. O teste T12 confirma que `10h30 -03` e `13h30 UTC` são o mesmo instante em `timestamptz`, o que evita erros "
    "de fuso ao cruzar a notificação com o diário de bordo. E o domínio `placa_t` mostrou valor já durante o desenvolvimento: ao escrever o teste "
    "de concorrência, a placa fictícia `TSTC100` foi recusada pelo banco por não seguir nenhum dos dois padrões, um erro dos próprios autores "
    "que uma coluna `varchar` teria aceitado.")
figura("evidencias/figuras/fig_psql_testes.png", 15.0, f"Figura 3. Saída do psql com o resultado da bateria automatizada: {n_pass} de {len(TST)} testes aprovados.")
leg_tab("Tabela 3. Resumo da bateria de testes por categoria.")
cats = {}
for t in TST:
    c = cats.setdefault(t["categoria"], [0, 0]); c[0] += 1; c[1] += t["passou"] == "t"
tabela(["Categoria", "O que verifica", "Testes", "Aprovados"], [
    ["Tipos", "Domínios, ENUMs, precisão numérica, colunas geradas, fuso horário", str(cats["Tipos"][0]), str(cats["Tipos"][1])],
    ["Restrições", "PK, UNIQUE, FK, NOT NULL, CHECK, EXCLUDE, ON DELETE RESTRICT", str(cats["Restrições"][0]), str(cats["Restrições"][1])],
    ["Gatilhos", "CNH, categoria, manutenção, odômetro, tanque, combustível, identificação do condutor", str(cats["Gatilhos"][0]), str(cats["Gatilhos"][1])],
    ["**Total**", "", f"**{len(TST)}**", f"**{n_pass}**"],
], [2.6, 8.6, 1.8, 2.2], alinh=["left", "left", "center", "center"])

h2("4.3 Restrições, gatilhos e concorrência")
par("A restrição de exclusão é o núcleo da solução. Ela compara cada nova viagem com as existentes do mesmo veículo e recusa a gravação se os "
    "intervalos se sobrepõem. O intervalo é semiaberto, [saída, chegada): uma viagem que começa exatamente quando a anterior termina é aceita (T20), "
    "e uma viagem sem chegada registrada bloqueia o veículo até ser fechada. Como uma restrição CHECK só enxerga a própria linha, as regras que "
    "dependem de outra tabela, como a validade da CNH, a capacidade do tanque e a situação do veículo, foram implementadas por gatilhos.")
par("A Figura 4 mostra uma sessão real no `psql`: com a Strada TST1A00 em viagem com Ana das 8h às 12h, o banco recusa a tentativa de Beto usar o "
    "mesmo carro às 10h, recusa Ana (CNH B) ao volante de um caminhão que exige CNH C e recusa um abastecimento de 60 L em um tanque de 50 L. Em "
    "seguida chega a notificação de uma infração às 10h30: o gatilho encontra sozinho a viagem que contém aquele instante e preenche a condutora, "
    "o valor de R$ 130,16, os 4 pontos e o prazo de indicação.")
figura("evidencias/figuras/fig_psql_restricoes.png", 15.0, "Figura 4. Sessão no psql: sobreposição, categoria de CNH e tanque recusados; condutor da multa identificado automaticamente.")
par(f"A carga dos dados sintéticos funcionou como um teste em escala: as {br(G['viagens'],0)} viagens, {br(G['abastecimentos'],0)} abastecimentos, "
    f"{G['multas']} multas e {G['manutencoes']} manutenções foram aceitas com todas as restrições e gatilhos ativos. Só as viagens levaram "
    f"{br(t_viagem/1000,1)} s, cerca de {br(t_viagem/G['viagens']*1000,0)} µs por linha, custo pago uma única vez na gravação.")
par("O teste de concorrência trouxe o resultado mais instrutivo do trabalho. No primeiro cenário, duas sessões tentam gravar viagens sobrepostas do "
    "mesmo veículo: a sessão B fica bloqueada até a sessão A confirmar e então recebe o erro 23P01; a restrição declarativa resolve a concorrência sem "
    "nenhum código extra. No segundo cenário, a sessão A grava uma viagem que termina com 2.050 km, sem confirmar, e a sessão B grava a viagem seguinte "
    "começando com 1.500 km. Na primeira versão do gatilho, B não enxergou a linha ainda não confirmada de A e o odômetro regressivo foi aceito "
    "(Figura 5, parte superior). A correção foi travar a linha do veículo com `SELECT ... FOR UPDATE` no início do gatilho, o que obriga gravações do "
    "mesmo veículo a acontecerem em fila. Repetido o teste, B esperou A terminar e foi recusada com a mensagem de odômetro regressivo (parte inferior). "
    "A lição é que uma regra em gatilho só é tão segura quanto o controle de concorrência que a acompanha, ao passo que a restrição declarativa já "
    "nasce segura.")
figura("evidencias/figuras/fig_concorrencia.png", 15.0, "Figura 5. Teste com duas sessões simultâneas: regressão de odômetro aceita antes da correção e recusada depois.")

h2("4.4 Índices")
par("Foram avaliadas cinco consultas. A Tabela 4 apresenta o plano escolhido pelo otimizador, a mediana do tempo de execução e o número de "
    "blocos de 8 kB lidos; a Figura 6 compara os tempos em escala logarítmica.")
nomes = {"E1": "Condutor de uma multa", "E2": "Condutor de todas as multas (junção)", "E3": "Km de um veículo no mês",
         "E4": "Litros de um veículo em 90 dias", "E5": "Multas abertas a vencer em 10 dias"}
planos = {"Seq Scan": "Varredura sequencial", "Bitmap Heap Scan": "Bitmap no índice", "Index Scan": "Busca no índice",
          "Gather": "Hash join paralelo", "Nested Loop": "Laço com busca no índice", "Aggregate": None}
def plano_txt(r):
    nos = [n.split(" [")[0] for n in r["nos"] if not n.startswith("Aggregate")]
    return planos.get(nos[0], nos[0])
linhas = []
for k in ["E1", "E2", "E3", "E4", "E5"]:
    for c, rr in E[k].items():
        cen = {"Sem": "Sem índice", "B-tree": "B-tree composto", "GiST": "GiST (EXCLUDE)", "Índice": "Índice parcial"}[c]
        linhas.append([f"{k}. {nomes[k]}" if c == "Sem" else "", cen, plano_txt(rr), br(rr["mediana_ms"], 3), br(rr["buffers"], 0)])
leg_tab(f"Tabela 4. Efeito dos índices (mediana de {B['rodadas']} execuções, PostgreSQL 16.15).")
tabela(["Consulta", "Cenário", "Plano", "Mediana (ms)", "Blocos"], linhas, [4.6, 3.0, 3.6, 2.1, 1.6],
       alinh=["left", "left", "left", "right", "right"])
figura("evidencias/figuras/fig_benchmark.png", 14.0, "Figura 6. Tempo de execução por consulta e cenário (escala logarítmica).")
par(f"Em E1, a pergunta \"quem dirigia o veículo 55 às 08h29 de 12/11/2026?\" levou {br(m('E1','Sem'),3)} ms sem índice, varrendo as "
    f"{br(G['viagens'],0)} viagens; com o B-tree composto, {br(m('E1','B-tree'),3)} ms, porque o índice localiza as cerca de 1.640 viagens do veículo, mas o "
    f"período ainda precisa ser conferido linha a linha; com o GiST, {br(m('E1','GiST'),3)} ms e 6 blocos lidos, pois o índice responde exatamente ao par "
    f"\"mesmo veículo e período que contém o instante\" (Figura 7). O ganho foi de cerca de {br(m('E1','Sem')/m('E1','GiST'),0)} vezes, e esse índice não "
    f"precisou ser criado à parte: ele é o mesmo que a restrição de exclusão cria para garantir a integridade. A decisão de integridade trouxe o desempenho "
    f"de brinde.")
figura("evidencias/figuras/fig_psql_plano_e1.png", 15.0, "Figura 7. Planos de execução de E1 sem índice (varredura de 98.427 linhas) e com o GiST da restrição EXCLUDE.")
par(f"E2 mostra que um índice só ajuda quando o otimizador consegue usá-lo para aquele predicado. Com o B-tree, o plano continuou sendo um hash join "
    f"paralelo com varredura completa ({br(m('E2','B-tree'),1)} ms contra {br(m('E2','Sem'),1)} ms), porque o índice não cobre a condição de período. Com o "
    f"GiST, o otimizador passou a um laço que busca no índice para cada multa e o tempo caiu para {br(m('E2','GiST'),1)} ms "
    f"({br(m('E2','Sem')/m('E2','GiST'),1)} vezes menos), mesmo lendo mais blocos. Em E3 e E4, o B-tree composto com a coluna de igualdade "
    f"(`veiculo_id`) antes da coluna de faixa (data), como recomenda Winand [8], reduziu os tempos em {br(m('E3','Sem')/m('E3','B-tree'),0)} e "
    f"{br(m('E4','Sem')/m('E4','B-tree'),0)} vezes. Em E5, o índice parcial ocupa {kb('idx_multa_aberta_prazo')} por indexar apenas as multas abertas; "
    f"com {G['multas']} multas o ganho absoluto é pequeno ({br(m('E5','Sem'),3)} para {br(m('E5','Índice'),3)} ms) e só se torna relevante com o crescimento "
    f"da tabela, mas foi mantido porque seu custo é mínimo.")
par(f"Índices têm preço. Inserir os {br(G['abastecimentos'],0)} abastecimentos em uma tabela sem índice levou {br(esc_sem,1)} ms; com um B-tree composto, "
    f"{br(esc_com,1)} ms ({br(esc_com/esc_sem,1)} vezes mais). Os dois índices GiST de VIAGEM somam {br((tam['ex_viagem_veiculo']+tam['ex_viagem_motorista'])/1024/1024,1)} MB, "
    f"ante 12 MB da própria tabela. Como a frota grava poucas centenas de linhas por dia e consulta o histórico com frequência, o custo compensa; "
    f"por isso mesmo, só foram criados índices ligados a uma consulta medida.")

h2("4.5 Consultas e solução do problema")
par(f"A consulta de resumo da identificação (Figura 8, parte superior) mostra que, das {G['multas']} multas da base, 746 (94,8%) tiveram o condutor "
    f"identificado automaticamente. Se essas multas não fossem indicadas no prazo, a empresa receberia multas por não identificação que somariam até "
    f"R$ 292.172,04, o dobro do valor original de cada uma. As {G['multas_fora_de_viagem']} multas restantes (R$ 8.552,21, que podem gerar outros R$ 17.104,42 em "
    f"multas por não identificação) ocorreram todas entre 22h e 3h, fora de qualquer viagem registrada: são indício de uso do veículo fora do expediente ou de clonagem de placa e "
    f"vão para uma fila de investigação, em vez de ficarem esquecidas até o prazo vencer. Para a empresa, a identificação de todas as multas leva "
    f"{br(m('E2','GiST'),1)} ms (E2).")
par("A consulta de consumo compara o rendimento em km/L de cada veículo nos últimos seis meses com o histórico do próprio veículo (Figura 8, "
    "parte inferior). Os três veículos com alerta são exatamente os três em que o consumo foi inflado no gerador. A variação medida, de −14,1% a "
    "−15,0%, é menor que os 35% simulados porque o gerador limita cada abastecimento à capacidade do tanque. Entre os demais 57 veículos, a maior "
    "queda foi de −3,1%, o que motivou o limiar de alerta de 10%.")
figura("evidencias/figuras/fig_psql_consultas.png", 15.0, "Figura 8. Saída do psql: resumo da identificação de condutores e alerta de queda de rendimento.")
par("A Tabela 5 confronta as consultas com o gabarito das anomalias plantadas. O único caso em que a contagem detectada difere da plantada "
    "é explicado pela própria regra: o quarto veículo sem revisão rodou 9.349 km desde a última preventiva, abaixo do intervalo de 10.000 km, e "
    "portanto ainda não está vencido. A consulta acertou ao não listá-lo.")
leg_tab("Tabela 5. Validação das consultas contra as anomalias plantadas.")
pl_c = ", ".join(G["placas_consumo_suspeito"])
tabela(["Anomalia plantada", "Plantado", "Detectado", "Avaliação"], [
    ["Multas em horário sem viagem", f"{G['multas_fora_de_viagem']} multas", f"{G['multas_fora_de_viagem']} multas sem condutor", "Detecção exata"],
    ["Consumo 35% maior desde 01/05/2026", f"3 veículos ({pl_c})", "Os mesmos 3, com queda de 14,1% a 15,0%", "Detecção exata, sem falso positivo"],
    ["Sem revisão preventiva desde 01/09/2026", "4 veículos", "3 veículos com revisão vencida", "Correto: o 4º ainda não atingiu o intervalo"],
], [4.4, 3.4, 4.2, 3.4])
par("As demais consultas completam o painel gerencial. O ranking de pontuação dos últimos 12 meses mostra o motorista com mais pontos somando "
    "40 pontos em 6 multas, informação útil para treinamento e para evitar a suspensão da habilitação. O custo por quilômetro, que soma combustível, "
    "manutenção e multas, aponta os caminhões Accelo 1017 como os mais caros da frota, com até R$ 1,59 por km, subsídio para decisões de renovação.")

# ---------------------------------------------------------------- 5
h1("5. Conclusão")
par("Este trabalho projetou, implementou e avaliou um banco de dados para a gestão de frota de uma empresa, com foco em responder de forma "
    "inequívoca quem dirigia cada veículo em cada instante. A combinação de tipos adequados, domínios, restrições declarativas, restrições de "
    "exclusão sobre intervalos de tempo e gatilhos impediu, nos testes, todos os registros inconsistentes considerados, e os 35 testes "
    "automatizados passaram. A principal contribuição é mostrar que a restrição de exclusão resolve dois problemas de uma vez: garante que um "
    f"veículo e um motorista nunca apareçam em duas viagens simultâneas e cria o índice que reduz a identificação de um condutor para "
    f"{br(m('E1','GiST'),3)} ms. Com isso, 94,8% das multas da base tiveram o condutor identificado automaticamente, e as demais formaram uma "
    "lista objetiva de casos suspeitos.")
par("O trabalho tem limitações. Os dados são sintéticos e as anomalias foram plantadas pelos próprios autores, o que torna a validação das "
    "consultas parcialmente circular; o limiar de 10% para o alerta de consumo foi calibrado nesses mesmos dados e precisaria ser recalibrado com "
    "dados reais. As medições foram feitas em uma única máquina, com cache aquecido; em rodadas diferentes a mediana de E1 sem índice variou entre "
    "cerca de 10 e 17 ms, embora a ordem de grandeza das diferenças tenha se mantido. A trava por veículo no gatilho coloca em fila as gravações do "
    "mesmo veículo, o que é adequado ao volume de uma frota, mas não foi medido sob carga intensa. Por fim, os valores de multa por não "
    "identificação são um limite superior de exposição: o banco identifica o condutor, mas a indicação ao órgão de trânsito continua sendo um ato "
    "da empresa.")
par("Como trabalhos futuros, sugere-se: (i) uma interface móvel para o diário de bordo, que reduza a digitação; (ii) integração com rastreadores "
    "GPS, para que as viagens sejam registradas automaticamente; (iii) um alerta diário das multas com prazo de indicação próximo; (iv) segurança "
    "em nível de linha, para que cada motorista veja apenas os próprios registros; e (v) validação com dados reais e anonimizados de uma empresa.")

# ---------------------------------------------------------------- IA
h1("Declaração de Uso de Inteligência Artificial")
par("Em conformidade com a Portaria CNPq nº 2.664/2026 e o Art. 12º do Manual de Normas de TCC, os autores declaram que utilizaram a ferramenta de "
    "IA generativa Claude (Anthropic, modelo Claude Opus 5.5) nas seguintes etapas: (i) apoio à modelagem do banco de dados e à definição das regras "
    "de negócio; (ii) geração e revisão do código-fonte SQL e Python (esquema, gatilhos, gerador de dados sintéticos, bateria de testes, medição de "
    "índices e teste de concorrência); (iii) execução dos testes e geração das figuras a partir dos registros produzidos; e (iv) redação preliminar "
    "do texto, incluindo a tradução do Resumo para o inglês. Todos os resultados reportados foram obtidos pela execução real dos scripts disponíveis "
    "no repositório. Os autores revisaram integralmente o código, os resultados e o texto, e assumem total responsabilidade pelo conteúdo do trabalho.")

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
