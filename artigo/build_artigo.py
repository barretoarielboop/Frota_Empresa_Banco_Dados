"""
build_artigo.py — monta o artigo no modelo SBC (.docx) a partir do modelo da disciplina.
Os números do texto vêm dos relatórios do robô (evidencias/robo_*.json), do gabarito dos
dados e de consultas ao banco `frota`.
Uso (na raiz):  python artigo/build_artigo.py <modelo.docx> <saida.docx>
"""
import json, os, re, shutil, sys, zipfile
from pathlib import Path
from xml.sax.saxutils import escape
from PIL import Image

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from app.db import conectar  # noqa: E402

MODELO, SAIDA = sys.argv[1], sys.argv[2]
TMP = "/tmp/artigo_mysql"
shutil.rmtree(TMP, ignore_errors=True)
zipfile.ZipFile(MODELO).extractall(TMP)
shutil.rmtree(os.path.join(TMP, "[trash]"), ignore_errors=True)

# ------------------------------------------------------------------ números
J = lambda n: json.load(open(RAIZ / "evidencias" / f"{n}.json", encoding="utf-8"))
RL, RM, RP, RA = J("robo_leve"), J("robo_medio"), J("robo_pesado"), J("robo_pesado_antes_indices")
G = json.load(open(RAIZ / "dados" / "gabarito.json", encoding="utf-8"))
con = conectar("frota")
with con.cursor() as cur:
    cur.execute("""SELECT COUNT(*) total, SUM(condutor_auto) ident, SUM(motorista_id IS NULL) sem,
                          SUM(IF(condutor_auto, 2*valor, 0)) nic, SUM(IF(motorista_id IS NULL, 2*valor, 0)) risco FROM multa""")
    MU = cur.fetchone()
    cur.execute("SELECT placa, variacao_pct FROM vw_consumo ORDER BY variacao_pct")
    CONS = cur.fetchall()
    cur.execute("SELECT COUNT(*) n FROM vw_revisao_pendente")
    REV = cur.fetchone()["n"]
    cur.execute("SELECT VERSION() v")
    VERSAO = cur.fetchone()["v"].split("-")[0]
con.close()

def br(x, nd=0):
    s = f"{float(x):,.{nd}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")

def etapa(rel, nome):
    return next(e for e in rel["etapas"] if e["nome"] == nome)

CP, CA = etapa(RP, "Carga")["resumo"], etapa(RA, "Carga")["resumo"]
IDX = etapa(RP, "Consultas e índices")["detalhes"]
CONC = etapa(RP, "Concorrência")["detalhes"]
pct_ident = 100 * float(MU["ident"]) / MU["total"]
alertas = [c for c in CONS if c["variacao_pct"] is not None and float(c["variacao_pct"]) < -10]
normais_min = min(float(c["variacao_pct"]) for c in CONS if c not in alertas and c["variacao_pct"] is not None)
ops_p = {d["operacao"]: d for d in etapa(RP, "Carga")["detalhes"] if "operacao" in d}
ops_a = {d["operacao"]: d for d in etapa(RA, "Carga")["detalhes"] if "operacao" in d}

exec(open(RAIZ / "artigo" / "_helpers.py", encoding="utf-8").read())

# ================================================================== CONTEÚDO
CAB = []
CAB.append(p(r("Frota sob Controle: Banco de Dados MySQL, Sistema Web e Robô de Testes para a Gestão de Caminhões", b=True, sz=32), '<w:spacing w:after="60"/><w:jc w:val="center"/>'))
CAB.append(p(r("Fleet Under Control: MySQL Database, Web System and Testing Robot for Truck Fleet Management", b=True, sz=28), '<w:spacing w:after="200"/><w:jc w:val="center"/>'))
CAB.append(p(r("[Nome do(a) Integrante 1]¹, [Nome do(a) Integrante 2]¹, [Nome do(a) Integrante 3]¹, [Nome do(a) Professor(a)]¹", b=True, sz=24), '<w:spacing w:after="80"/><w:jc w:val="center"/>'))
CAB.append(p(r("¹[Curso] — [Nome da Instituição]", sz=24), '<w:spacing w:after="20"/><w:jc w:val="center"/>'))
CAB.append(p(r("[Cidade, Estado] – [Sigla-UF]", sz=24), '<w:spacing w:after="20"/><w:jc w:val="center"/>'))
CAB.append(p(r("{integrante1,integrante2,integrante3,professor}@dominio.edu.br", sz=20, fonte=COUR), '<w:spacing w:after="280"/><w:jc w:val="center"/>'))

resumo = (f"Transportadoras recebem multas semanas depois da infração, só com placa e horário, e têm 30 dias para indicar o condutor; "
    f"sem isso, pagam outra multa de valor dobrado. Além disso, raramente conferem o diesel contra a quilometragem ou controlam revisões. "
    f"Este trabalho apresenta um sistema de gestão de frota de caminhões com banco de dados MySQL 8, API em Python (FastAPI), front-end web "
    f"e um robô de testes acionado por um botão, que testa a integridade, a concorrência, a carga e os índices do banco e devolve uma nota "
    f"de 0 a 100. As regras de negócio ficam no próprio banco, em restrições, colunas calculadas e gatilhos com trava de linha. Com três anos "
    f"de dados sintéticos ({G['caminhoes']} caminhões, {br(G['viagens'])} viagens), o banco identificou automaticamente o condutor de "
    f"{br(pct_ident, 1)}% das multas, e 50 usuários disputando o mesmo caminhão resultaram em exatamente uma reserva. O robô encontrou dois "
    f"defeitos reais, um de regra e um de desempenho; após as correções, a nota passou de {RA['nota']} para {RP['nota']} na intensidade máxima.")
abstract = (f"Trucking companies receive traffic fines weeks after the offense, with only plate and time, and have 30 days to name the "
    f"driver; otherwise they pay an additional fine worth twice the original. They also rarely check fuel against mileage or track "
    f"maintenance. This paper presents a truck fleet management system with a MySQL 8 database, a Python (FastAPI) API, a web front-end "
    f"and a one-click testing robot that exercises integrity, concurrency, load and indexes and returns a 0–100 score. Business rules live "
    f"in the database as constraints, generated columns and row-locking triggers. With three years of synthetic data ({G['caminhoes']} "
    f"trucks, {G['viagens']:,} trips), the database automatically identified the driver of {pct_ident:.1f}% of the fines, and 50 users "
    f"competing for the same truck produced exactly one booking. The robot found two real defects, one in a rule and one in performance; "
    f"after the fixes, the score at maximum intensity rose from {RA['nota']} to {RP['nota']}.")
CAB.append(p(r("Resumo.  ", b=True, i=True) + r(resumo, i=True), '<w:spacing w:after="60"/><w:ind w:left="454" w:right="454"/><w:jc w:val="both"/>'))
CAB.append(p(r("Palavras-chave: ", b=True) + r("banco de dados, MySQL, gestão de frota, testes automatizados, concorrência."), '<w:spacing w:after="200"/>'))
CAB.append(p(r("Abstract.  ", b=True, i=True) + r(abstract, i=True), '<w:spacing w:after="60"/><w:ind w:left="454" w:right="454"/><w:jc w:val="both"/>'))
CAB.append(p(r("Keywords: ", b=True) + r("database, MySQL, fleet management, automated testing, concurrency."), '<w:spacing w:after="100"/>'))

# ---------------------------------------------------------------- 1
h1("1. Introdução")
par("Uma transportadora com dezenas de caminhões e motoristas que se revezam lida todo dia com quatro registros: viagens, abastecimentos, "
    "multas e manutenções. Em planilhas, três perguntas ficam sem resposta confiável: quem dirigia cada caminhão em cada instante, se o diesel "
    "pago corresponde aos quilômetros rodados e quais caminhões passaram da revisão. A primeira custa caro. Nas autuações sem abordagem, como "
    "radares, o proprietário tem 30 dias, contados da notificação, para indicar o condutor (CTB, art. 257, § 7º) [1], prazo ampliado de 15 "
    "para 30 dias pela Lei nº 14.071/2020 [2]; se o veículo é de pessoa jurídica e ninguém é indicado, lavra-se nova multa no valor de duas "
    "vezes a original (§ 8º) [3]. Como a notificação traz só placa e horário, um registro em que dois motoristas aparecem com o mesmo caminhão "
    "na mesma hora, ou nenhum, deixa a empresa sem ter quem indicar.")
par("O objetivo deste trabalho é construir e avaliar um sistema que resolva esse problema para uma frota de caminhões (Tema 28): (i) um banco "
    "MySQL cujas regras impeçam registros contraditórios; (ii) uma API e um front-end para o gestor; e (iii) um robô de testes, acionado por um "
    "botão, que submete o banco a casos inválidos, disputas simultâneas e carga, e informa como ele está se saindo. A Seção 2 apresenta os "
    "trabalhos relacionados; a 3, a metodologia; a 4, a solução e os resultados; e a 5, as conclusões.")

# ---------------------------------------------------------------- 2
h1("2. Trabalhos Relacionados")
par("O modelo relacional de Codd [4] trata a integridade como parte do modelo de dados. Elmasri e Navathe [5] classificam as restrições em "
    "domínio, chave, entidade e integridade referencial, e observam que regras semânticas complexas exigem gatilhos; Silberschatz, Korth e "
    "Sudarshan [6] lembram que regras declaradas no SGBD valem para qualquer aplicação. O MySQL 8.0 [7] passou a aplicar restrições CHECK "
    "(antes ignoradas) e oferece colunas geradas, funções de janela, `EXPLAIN ANALYZE` e leituras com trava (`FOR UPDATE`, `FOR SHARE`), mas "
    "não tem restrição de exclusão sobre intervalos nem permite chamar funções armazenadas dentro de CHECK. Winand [8] mostra que um índice "
    "composto deve seguir a consulta, com colunas de igualdade antes das de faixa. No domínio, Pereira [9] e Lima Filho [10] desenvolveram "
    "sistemas de gestão de frota com controle de consumo e manutenção, e o TCE-MT [11] lista controles internos esperados, como o registro de "
    "utilização e de abastecimento. Esses trabalhos concentram as regras na aplicação; aqui elas ficam no banco e são verificadas por um robô "
    "que roda sob concorrência, o que revela falhas que testes de um usuário só não mostram.")

# ---------------------------------------------------------------- 3
h1("3. Metodologia")
par(f"O sistema usa MySQL {VERSAO} (o grupo usa 8.0.47), Python 3 com FastAPI e PyMySQL, e HTML, CSS e JavaScript puros. Todo o código, os "
    "dados e as evidências estão em https://github.com/barretoarielboop/Frota_Empresa_Banco_Dados. O desenvolvimento seguiu ciclos de teste "
    "antes do código: cada regra ganhou primeiro um teste que falhava (pytest) e só então a implementação; ao final, 58 testes automatizados "
    "cobrem o banco, a API e o robô. Como não há dados reais disponíveis (e dados de motoristas são protegidos pela LGPD), um gerador com "
    "semente fixa simula três anos de uma transportadora fictícia de Aracaju por eventos: cada caminhão e cada motorista só faz uma viagem por "
    "vez, com abastecimentos, revisões e multas coerentes. Três anomalias foram plantadas e registradas em um gabarito: três caminhões passam a "
    "gastar 35% mais diesel por km; cerca de 5% das multas ocorrem de madrugada, sem viagem; e três caminhões deixam de fazer revisão.")
par("O robô de testes roda em um banco separado (`frota_teste`), recriado a cada execução, e tem quatro etapas: **integridade** (45 casos "
    "com resultado esperado, cada um em um ponto de salvamento desfeito, mais um controle negativo que confirma que o verificador reprova "
    "expectativas erradas); **concorrência** (N conexões disparadas ao mesmo tempo por uma barreira); **carga** (usuários virtuais por um tempo "
    "fixo, com operações reais misturadas, medindo vazão e latência e conferindo, ao final, nove regras nos dados gravados); e **consultas e "
    "índices** (o `EXPLAIN` confirma o índice usado e cada consulta é medida 15 vezes com e sem ele). As intensidades leve, médio e pesado "
    "usam 10/8, 25/20 e 50/40 usuários (concorrência/carga). A nota é a média ponderada das etapas (35, 25, 25 e 15).")

# ---------------------------------------------------------------- 4
h1("4. Desenvolvimento e Resultados")
h2("4.1 Arquitetura e modelo do banco")
par("A Figura 1 resume a arquitetura. O navegador conversa com a API, que traduz cada erro do MySQL em uma mensagem legível; o robô roda "
    "dentro da API, mas só abre conexões com o banco de teste e grava no banco principal apenas o relatório. A Figura 2 mostra o modelo "
    "físico: caminhões e motoristas são cadastros, e viagens, abastecimentos, multas e manutenções são eventos ligados a eles.")
figura(str(RAIZ / "docs/diagrama/arquitetura.png"), 15.0, "Figura 1. Arquitetura do sistema.")
figura(str(RAIZ / "docs/diagrama/der.png"), 15.0, "Figura 2. Modelo físico do banco (PK, UQ, FK, tipos, validações ✓ e gatilhos em destaque).")
par("As decisões de projeto seguiram uma ordem de preferência: tipo ou restrição declarativa sempre que possível, e gatilho só quando a regra "
    "depende de outra tabela (Tabela 1). Três adaptações ao MySQL merecem nota. Sem restrição de exclusão, a regra \"um caminhão em uma viagem "
    "por vez\" virou gatilho que trava a linha do caminhão e a do motorista com `SELECT ... FOR UPDATE`, sempre nessa ordem para evitar impasse. "
    "Como CHECK não chama funções, os dígitos do CPF são validados por gatilho. E como `DATETIME` não guarda fuso, todos os horários são locais.")
leg_tab("Tabela 1. Regras de negócio e mecanismo no banco.")
tabela(["Regra", "Mecanismo"], [
    ["Placa antiga ou Mercosul; RENAVAM; ano; tanque; carga máxima", "CHECK com `REGEXP_LIKE` e faixas"],
    ["CPF com dígitos verificadores", "função `fn_cpf_valido` + gatilho"],
    ["Caminhão e motorista em uma viagem por vez", "gatilho + `FOR UPDATE` + busca no índice `(caminhao_id, saida, fim)`"],
    ["CNH válida e de categoria suficiente (C < D < E); carga ≤ capacidade", "gatilho; ENUM ordenado compara categorias"],
    ["Odômetro nunca regride (viagens e abastecimentos), inclusive em lançamento retroativo", "gatilho confere o registro anterior e o seguinte"],
    ["Abastecimento ≤ tanque; ARLA 32 ≤ 100 L", "gatilho"],
    ["Caminhão na oficina não viaja; manutenções não se sobrepõem", "gatilhos de manutenção e de viagem"],
    ["Valor, pontos e prazo de indicação da multa conforme o CTB", "colunas geradas + CHECK do fator"],
    ["Condutor da multa = motorista da viagem do instante da infração", "gatilho `trg_multa_bi`"],
], [9.0, 6.4], sz=17)

h2("4.2 O sistema em funcionamento")
par("O front-end tem painel de indicadores (Figura 3), telas de cadastro, relatórios e a tela do robô. O painel reúne o que o gestor "
    "precisa ver primeiro: viagens em andamento, multas que vencem em até 7 dias, multas sem condutor, revisões vencidas e alertas de consumo.")
figura(str(RAIZ / "evidencias/telas/painel.png"), 14.5, "Figura 3. Painel da frota com os indicadores calculados pelo banco.")
par("Quando o usuário tenta algo proibido, a recusa "
    "vem do banco e aparece no formulário (Figura 4): o caminhão escolhido já está em viagem, e o MySQL recusa a nova viagem com a mensagem "
    "do gatilho. Ao lançar uma multa sem informar o motorista, o banco encontra sozinho a viagem que contém o instante da infração.")
figura(str(RAIZ / "evidencias/telas/recusa_viagem.png"), 11.5, "Figura 4. Tela de nova viagem: o banco recusa um caminhão que já está em viagem.")

h2("4.3 Robô de testes")
par(f"A Figura 5 mostra o relatório do robô na intensidade pesada, sobre o banco de teste com os três anos completos ({br(G['viagens'])} viagens). "
    f"A Tabela 2 resume as três intensidades. Na concorrência, {CONC[0]['tentativas']} conexões tentaram reservar o mesmo caminhão no mesmo "
    f"instante: houve {CONC[0]['sucessos']} sucesso e {CONC[0]['recusas_pela_regra']} recusas pela regra, sem nenhum impasse. Nos cenários "
    f"sequenciais, a segunda sessão ficou bloqueada por cerca de {br(CONC[2]['espera_ms'])} ms, até a primeira confirmar, e então foi recusada "
    f"por odômetro regressivo; o mesmo ocorreu quando um caminhão entrou na oficina enquanto outra pessoa agendava uma viagem para ele "
    f"(Figura 6).")
figura(str(RAIZ / "evidencias/telas/robo_concorrencia.png"), 14.5, "Figura 6. Detalhe da etapa de concorrência, com as mensagens reais do MySQL.")
figura(str(RAIZ / "evidencias/telas/robo_resultado.png"), 13.0, f"Figura 5. Relatório do robô (intensidade pesada): nota {RP['nota']}.")
def linha(nome, R):
    c = etapa(R, "Carga")["resumo"]
    return [nome, f"{R['banco_de_teste']['viagens']:,}".replace(",", "."), f"{etapa(R,'Integridade')['resumo']['aprovados']}/45",
            f"{etapa(R,'Concorrência')['resumo']['usuarios_simultaneos']} → 1", f"{c['usuarios_virtuais']}", br(c["vazao_ops"]),
            br(c["latencia"]["p95_ms"], 1), str(c["erros_inesperados"]), str(c["violacoes_de_regra"]), str(R["nota"])]
leg_tab("Tabela 2. Resultados do robô por intensidade (após as correções).")
tabela(["Intens.", "Viagens", "Integr.", "Disputa", "Usuários", "op/s", "p95 (ms)", "Erros", "Violações", "Nota"],
       [linha("Leve", RL), linha("Médio", RM), linha("Pesado", RP)], [1.6, 1.6, 1.4, 1.5, 1.6, 1.3, 1.6, 1.2, 1.7, 1.1],
       sz=17, alinh=["left"] + ["right"] * 9)

h2("4.4 O que o robô encontrou")
par(f"O valor do robô apareceu justamente quando ele falhou. Na primeira execução, a etapa de carga registrou **17 violações de regra** e **534 "
    f"erros** no relatório de consumo. A causa: os gatilhos conferiam o odômetro apenas contra o registro anterior. Dois usuários lançando "
    f"abastecimentos ao mesmo tempo gravaram, por exemplo, um registro às 03h55 com 358.755 km depois de outro às 04h10 com 358.537 km. "
    f"Os testes de um único usuário nunca tinham exercitado esse caso. A correção fez os gatilhos conferirem também o registro seguinte; dois "
    f"testes novos reproduziam o defeito (falharam antes e passaram depois), e as violações caíram a zero. Na intensidade pesada, o robô apontou "
    f"ainda um problema de desempenho (Tabela 3): a contagem de viagens em andamento varria as 88 mil viagens. Um índice em `chegada` e um "
    f"índice de cobertura para abastecimentos elevaram a vazão em {br(100 * (CP['vazao_ops'] / CA['vazao_ops'] - 1))}%. Antes disso, durante a "
    f"carga dos dados, a conferência de sobreposição percorria toda a agenda do caminhão; trocá-la pela busca da última viagem anterior no índice "
    f"reduziu a carga de 336 s para 23 s.")
leg_tab("Tabela 3. Intensidade pesada antes e depois das correções apontadas pelo robô.")
tabela(["Medida (40 usuários, 30 s)", "Antes", "Depois"], [
    ["Vazão (op/s)", br(CA["vazao_ops"], 1), br(CP["vazao_ops"], 1)],
    ["Latência p95 / p99 (ms)", f"{br(CA['latencia']['p95_ms'], 0)} / {br(CA['latencia']['p99_ms'], 0)}", f"{br(CP['latencia']['p95_ms'], 0)} / {br(CP['latencia']['p99_ms'], 0)}"],
    ["Painel, média (ms)", br(ops_a["painel"]["media_ms"], 1), br(ops_p["painel"]["media_ms"], 1)],
    ["Abastecer, média (ms)", br(ops_a["abastecer"]["media_ms"], 1), br(ops_p["abastecer"]["media_ms"], 1)],
    ["Relatório de consumo, média (ms)", br(ops_a["relatorio_consumo"]["media_ms"], 0), br(ops_p["relatorio_consumo"]["media_ms"], 0)],
    ["Violações de regra / erros inesperados", f"{CA['violacoes_de_regra']} / {CA['erros_inesperados']}", f"{CP['violacoes_de_regra']} / {CP['erros_inesperados']}"],
    ["Nota da etapa de carga / nota geral", f"{etapa(RA,'Carga')['nota']} / {RA['nota']}", f"{etapa(RP,'Carga')['nota']} / {RP['nota']}"],
], [8.4, 3.5, 3.5], sz=17, alinh=["left", "right", "right"])
par("A etapa de índices confirmou no `EXPLAIN` que as consultas críticas usam os índices previstos (Tabela 4). A maior diferença está na "
    "conferência da agenda usada pelo gatilho, executada a cada nova viagem. Na fila de multas abertas, o MySQL preferiu ler a tabela inteira "
    "no banco de teste, onde a própria carga deixa a maioria das multas abertas; no banco real, com poucas abertas, ele usa o índice e lê 6 "
    "linhas. Por isso o robô aceita a varredura quando a consulta devolve mais de 20% da tabela.")
leg_tab("Tabela 4. Consultas críticas com e sem índice (pesado; mediana de 15 execuções).")
tabela(["Consulta", "Índice", "Com (ms)", "Sem (ms)", "Ganho"],
       [[d["consulta"], d["indice_esperado"] if d["indices_usados"] else "varredura (pouco seletiva)",
         br(d["ms_com_indice"], 3), br(d["ms_sem_indice"], 3), (br(d["ganho_x"], 1) + "×") if d["ganho_x"] else "—"] for d in IDX],
       [6.2, 3.9, 1.8, 1.8, 1.4], sz=16, alinh=["left", "left", "right", "right", "right"])

h2("4.5 Solução do problema")
par(f"No banco principal, {br(MU['ident'])} das {br(MU['total'])} multas ({br(pct_ident, 1)}%) tiveram o condutor identificado automaticamente; "
    f"sem indicação no prazo, gerariam até R$ {br(MU['nic'], 2)} em multas por não identificação. As {MU['sem']} restantes ocorreram todas de "
    f"madrugada, fora de qualquer viagem: são exatamente as {G['multas_fora_de_viagem']} plantadas e vão para investigação, como possível uso "
    f"indevido ou clonagem de placa. O relatório de consumo apontou exatamente os três caminhões plantados (queda de "
    f"{br(abs(float(alertas[-1]['variacao_pct'])), 1)}% a {br(abs(float(alertas[0]['variacao_pct'])), 1)}% no km/L), enquanto nos demais a maior "
    f"queda foi de {br(abs(normais_min), 1)}%; e as {REV} revisões vencidas são os três caminhões plantados. O painel reúne esses alertas com as "
    f"multas que vencem em até 7 dias.")

# ---------------------------------------------------------------- 5
h1("5. Conclusão")
par("O trabalho entregou um banco MySQL que impede registros contraditórios sobre viagens, abastecimentos, multas e manutenções; um sistema "
    "web para o gestor; e um robô de testes que avalia o banco com um clique. A principal lição é que regras corretas para um usuário podem "
    "falhar com vários ao mesmo tempo: o robô encontrou, sob concorrência, um defeito de odômetro que os 45 testes de um usuário "
    "existentes até então não tinham revelado, e, sob carga, um gargalo de desempenho. As duas correções foram comprovadas por novos testes e pela nota, que chegou a 100 nas "
    "três intensidades.")
par("Como limitações, os dados são sintéticos e as anomalias foram plantadas pelos autores, o que torna parcialmente circular a validação "
    "das consultas; as medições usaram uma única máquina, com MySQL 8.0.46; e o relatório de consumo, que recalcula todo o histórico com função "
    "de janela, ainda leva cerca de 1,2 s sob 40 usuários. Como trabalhos futuros, sugerem-se uma tabela de resumo mensal de consumo, "
    "autenticação de usuários, integração com rastreadores GPS para registrar viagens automaticamente e validação com dados reais anonimizados.")

# ---------------------------------------------------------------- IA
h1("Declaração de Uso de Inteligência Artificial")
par("Em conformidade com a Portaria CNPq nº 2.664/2026 e o Art. 12º do Manual de Normas de TCC, os autores declaram que utilizaram a ferramenta "
    "de IA generativa Claude (Anthropic, modelo Claude Opus 5.5) nas etapas de: (i) apoio à modelagem e às regras de negócio; (ii) geração e "
    "revisão do código-fonte SQL, Python, HTML, CSS e JavaScript; (iii) execução dos testes e do robô e geração das figuras a partir dos "
    "resultados; e (iv) redação preliminar do texto e tradução do Resumo. Todos os resultados foram obtidos pela execução real do código do "
    "repositório. Os autores revisaram integralmente o código, os resultados e o texto, e assumem total responsabilidade pelo conteúdo.")

h1("Referências")
for t in [
    "[1] BRASIL. Lei nº 9.503, de 23 de setembro de 1997. Institui o Código de Trânsito Brasileiro. Diário Oficial da União, Brasília, DF, 24 set. 1997.",
    "[2] BRASIL. Lei nº 14.071, de 13 de outubro de 2020. Altera a Lei nº 9.503, de 23 de setembro de 1997. Diário Oficial da União, Brasília, DF, 14 out. 2020.",
    "[3] BRASIL. Lei nº 14.229, de 21 de outubro de 2021. Altera a Lei nº 9.503, de 23 de setembro de 1997, entre outras. Diário Oficial da União, Brasília, DF, 22 out. 2021.",
    "[4] CODD, E. F. A relational model of data for large shared data banks. Communications of the ACM, v. 13, n. 6, p. 377–387, 1970.",
    "[5] ELMASRI, R.; NAVATHE, S. B. Sistemas de banco de dados. 7. ed. São Paulo: Pearson, 2018.",
    "[6] SILBERSCHATZ, A.; KORTH, H. F.; SUDARSHAN, S. Database system concepts. 7. ed. New York: McGraw-Hill, 2020.",
    "[7] ORACLE. MySQL 8.0 Reference Manual. Disponível em: https://dev.mysql.com/doc/refman/8.0/en/. Acesso em: 28 nov. 2026.",
    "[8] WINAND, M. SQL performance explained. Viena: Markus Winand, 2012.",
    "[9] PEREIRA, R. A. Sistema para gestão de frotas de veículos. 2016. Trabalho de Conclusão de Curso (Bacharelado em Sistemas de Informação) – Universidade Regional de Blumenau, Blumenau, 2016.",
    "[10] LIMA FILHO, D. R. C. de. Protótipo de um sistema web para controle de veículos. 2018. Trabalho de Conclusão de Curso (Tecnologia em Sistemas para Internet) – Instituto de Educação Superior da Paraíba, João Pessoa, 2018.",
    "[11] MATO GROSSO. Tribunal de Contas do Estado. Avaliação de controles internos: gestão de frotas. Cuiabá: TCE-MT, [s.d.]. Disponível em: https://www.tce.mt.gov.br/conteudo/download/avaliacao-de-controles-internos-gestao-de-frotaspdf/77311. Acesso em: 28 nov. 2026.",
]:
    ref(t)

exec(open(RAIZ / "artigo" / "_grava.py", encoding="utf-8").read())
