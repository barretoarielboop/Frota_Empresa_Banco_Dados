# TransSergipe · Gestão de Frota de Caminhões (Tema 28)

Sistema para uma transportadora controlar **viagens, abastecimentos, multas e manutenção** dos
caminhões, com as regras garantidas pelo próprio **MySQL 8**, uma **API em Python (FastAPI)**, um
**front-end web** e um **robô de testes** que estressa o banco e dá uma nota de 0 a 100.

Artigo (modelo SBC): `artigo/Artigo_Frota_Caminhoes_Tema28.docx` · Diagrama: `docs/diagrama/der.png`

## O problema

A notificação de multa chega semanas depois, só com a placa e o horário. A empresa tem 30 dias
para indicar quem dirigia (CTB, art. 257, §7º); se não indica, recebe outra multa de valor dobrado
(§8º). Sem um registro confiável de quem estava com cada caminhão, ninguém sabe quem indicar.
Além disso, ninguém confere o diesel contra a quilometragem e as revisões ficam para trás.

## O que o banco garante

| Regra | Como |
|---|---|
| Caminhão e motorista em uma viagem por vez (mesmo com várias pessoas cadastrando ao mesmo tempo) | gatilho + `SELECT ... FOR UPDATE` |
| CNH válida e da categoria certa (C, D ou E) | gatilho |
| Carga até o limite do caminhão; diesel até o tamanho do tanque | gatilhos |
| Odômetro nunca volta (inclusive em lançamentos retroativos) | gatilhos |
| Caminhão na oficina não sai em viagem | gatilhos de manutenção |
| Condutor da multa preenchido sozinho, pela viagem do horário da infração | gatilho |
| Valor, pontos e prazo da multa conforme o CTB | colunas calculadas + CHECK |
| Placa (antiga/Mercosul), CPF com dígitos verificadores, RENAVAM | CHECK + gatilho |

## Como rodar no Windows

1. **Requisitos:** MySQL 8.0 (já instalado), [Python 3.10+](https://www.python.org/downloads/)
   (marque "Add Python to PATH") e [Git](https://git-scm.com/).
2. **Baixar o projeto** (no Prompt de Comando ou PowerShell):
   ```
   git clone https://github.com/barretoarielboop/Frota_Empresa_Banco_Dados.git
   cd Frota_Empresa_Banco_Dados
   pip install -r requirements.txt
   ```
3. **Configurar a senha do MySQL:** copie `.env.example` para `.env` e troque `sua_senha_aqui`
   pela senha do seu usuário `root`:
   ```
   copy .env.example .env
   notepad .env
   ```
4. **Criar o banco com 3 anos de dados de exemplo** (leva de 30 s a 2 min):
   ```
   python scripts/criar_banco.py
   ```
5. **Ligar o sistema:**
   ```
   uvicorn app.main:app
   ```
   (se o Windows disser que `uvicorn` não foi encontrado, use `python -m uvicorn app.main:app`)
   e abrir **http://localhost:8000** no navegador. A documentação da API fica em
   http://localhost:8000/docs.

Para ver o diagrama no MySQL Workbench: *Database → Reverse Engineer…* e escolha o banco `frota`.
Os scripts SQL (`sql/01_schema.sql`, `02_gatilhos.sql`, `03_views_indices.sql`) também rodam
direto no Workbench.

## Robô de testes

Na aba **Robô de Testes**, escolha a intensidade e clique em **Executar teste**. O robô recria um
banco separado (`frota_teste`), então **seus dados nunca são alterados**, e roda quatro etapas:

1. **Integridade:** 45 casos válidos e inválidos, cada um com o resultado esperado, mais um
   controle negativo que prova que o verificador reprova quando deve.
2. **Concorrência:** 10, 25 ou 50 usuários reservam o mesmo caminhão no mesmo instante (só um
   pode conseguir); disputa de motorista; corrida de odômetro; oficina × agendamento.
3. **Carga:** 8, 20 ou 40 usuários virtuais operando ao mesmo tempo; mede vazão e latência e, no
   fim, confere 9 regras nos dados gravados.
4. **Consultas e índices:** confere no `EXPLAIN` se as consultas críticas usam o índice e mede
   o tempo com e sem ele.

Os relatórios ficam no histórico (tabela `robo_execucao`) e em `evidencias/robo_*.json`.

## Testes automatizados

```
pytest
```
São 58 testes (banco, API e robô). Eles criam os bancos `frota_pytest` e `frota_teste`; o usuário
do MySQL precisa de permissão para criar bancos (o `root` tem).

## Estrutura

```
sql/            esquema, gatilhos, visões e índices (MySQL 8)
dados/          gerador de dados sintéticos + gabarito das anomalias plantadas
app/            API FastAPI (rotas, erros traduzidos) e o robô (app/robo/)
static/         front-end (HTML, CSS, JS puros)
tests/          pytest
evidencias/     relatórios do robô, capturas de tela, achados
docs/           diagrama ER, projeto e plano
artigo/         gerador do artigo SBC e o .docx
```

Todos os dados são fictícios (nomes, CPFs válidos pelo algoritmo, placas).
A versão anterior em PostgreSQL está na branch `versao-postgresql`.
