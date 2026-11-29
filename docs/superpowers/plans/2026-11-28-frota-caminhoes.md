# Sistema de Gestão de Frota de Caminhões — Plano de Implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Banco MySQL + API FastAPI + front-end + robô de testes + artigo SBC para a frota de caminhões (Tema 28).

**Architecture:** Regras de negócio no MySQL (CHECK, colunas geradas, gatilhos com trava de linha). API fina em FastAPI/PyMySQL expõe CRUD, painel e o robô; front-end estático servido pela API. Robô roda num banco `frota_teste` recriado a cada execução.

**Tech Stack:** MySQL 8.0, Python 3.10+, FastAPI, Uvicorn, PyMySQL, pytest, HTML/CSS/JS puro, Graphviz.

**Spec:** `docs/superpowers/specs/2026-11-28-frota-caminhoes-design.md`

## Global Constraints
- MySQL 8.0 (usuário tem 8.0.47); InnoDB; utf8mb4 / utf8mb4_0900_ai_ci.
- Regras violadas: `SIGNAL SQLSTATE '45000'` com mensagem em português.
- Robô nunca conecta ao banco `frota`; só a `frota_teste`.
- Configuração por `.env` (MYSQL_HOST, MYSQL_PORT, MYSQL_USER, MYSQL_PASSWORD, MYSQL_DB=frota).
- Rodar: `pip install -r requirements.txt`; `python scripts/criar_banco.py`; `uvicorn app.main:app`.
- Valores CTB: leve 88,38/3 pts; média 130,16/4; grave 195,23/5; gravíssima 293,47/7 (×fator); prazo de indicação = notificação + 30 dias.
- Intervalo de viagem semiaberto [saida, chegada); chegada NULL = em andamento (bloqueia).

## Review Focus
1. Várias requisições simultâneas reservando o mesmo caminhão → exatamente 1 sucesso (teste em Task 2 e no robô).
2. Multa exatamente no instante da chegada → pertence à viagem seguinte, não à que terminou (Task 2).
3. Nova viagem enquanto outra do mesmo caminhão está em andamento (chegada NULL) → recusada (Task 2).
4. Robô executado enquanto o sistema é usado → banco `frota` intacto (contagens antes/depois, Task 5).
5. Data vinda do `<input type=datetime-local>` ("2026-11-28T14:30") e nomes com acento → aceitos pela API (Task 4).

---

### Task 1: Ambiente e esqueleto
**Files:** `requirements.txt`, `.env.example`, `app/config.py`, `app/db.py`, `scripts/criar_banco.py`, `README.md`
**Produces:** `db.conectar(database: str | None = None) -> pymysql.Connection` (autocommit False, DictCursor); `criar_banco.recriar(nome: str, com_dados: bool)`.
- [ ] Instalar MySQL 8.0 no ambiente de desenvolvimento e confirmar `SELECT VERSION()`.
- [ ] Criar arquivos; `python scripts/criar_banco.py --help` funciona.
- [ ] Commit.

### Task 2: Esquema, gatilhos, visões e índices
**Files:** `sql/01_schema.sql`, `sql/02_gatilhos.sql`, `sql/03_views_indices.sql`, `tests/test_banco.py`
**Produces:** tabelas `caminhao, motorista, viagem, abastecimento, multa, manutencao, robo_execucao`; visões `vw_multas_abertas, vw_consumo, vw_revisao_pendente, vw_custo_km`; função `fn_cpf_valido(c CHAR(11)) RETURNS BOOL`.
- [ ] Testes (pytest, banco `frota_pytest`): placa inválida (3819 check), CPF inválido (45000), UNIQUE placa (1062), FK (1452), sobreposição caminhão (45000), sobreposição motorista, viagem encostada aceita, em andamento bloqueia, CNH vencida, categoria insuficiente, carga > capacidade, odômetro regressivo, tanque excedido, caminhão em manutenção, multa identificada, multa no instante da chegada → viagem seguinte, multa fora de viagem → NULL, valor/pontos/prazo gerados, concorrência 10 threads → 1 sucesso.
- [ ] Rodar: falham.
- [ ] Implementar SQL; rodar: passam.
- [ ] Commit.

### Task 3: Dados sintéticos
**Files:** `dados/gerar_dados.py`, `dados/gabarito.json` (gerado)
**Produces:** `gerar(semente: int, escala: float) -> dict[str, list[dict]]`; `carregar(conn, dados)`.
- [ ] 40 caminhões, 70 motoristas, 3 anos; anomalias plantadas (multas fora de viagem, 3 caminhões com consumo +35%, 3 sem revisão); carga com gatilhos ativos sem erro; gabarito confere com visões.
- [ ] Commit.

### Task 4: API
**Files:** `app/main.py`, `app/rotas/*.py`, `tests/test_api.py`
**Produces:** `GET/POST /api/{caminhoes,motoristas,viagens,abastecimentos,multas,manutencoes}`, `PATCH /api/viagens/{id}/encerrar`, `GET /api/painel`, `GET /api/relatorios/{consumo,revisoes,custo_km,multas_abertas}`; erro de regra → HTTP 422 `{"erro": "<mensagem do banco>"}`.
- [ ] Testes com TestClient (datetime-local, acentos, 422 legível); implementar; passar; commit.

### Task 5: Robô de testes
**Files:** `app/robo/{__init__,integridade,concorrencia,carga,indices,nota}.py`, `app/rotas/robo.py`, `tests/test_robo.py`
**Produces:** `executar(intensidade: Literal['leve','medio','pesado']) -> dict` com `{"nota": int, "etapas": [{"nome","nota","status","detalhes":[...]}], "duracao_s"}`; `POST /api/robo/executar`, `GET /api/robo/historico`.
- [ ] Testes: execução leve retorna 4 etapas, nota 0–100; contagens do banco `frota` iguais antes/depois; controle negativo marca falha.
- [ ] Implementar; passar; commit.

### Task 6: Front-end
**Files:** `static/index.html`, `static/app.js`, `static/estilo.css`
- [ ] Abas, tabelas, formulários, painel, aba do robô com botão, barra de progresso e relatório; verificar no navegador (captura de tela); commit.

### Task 7: Diagrama e evidências
**Files:** `docs/diagrama/der.dot` → `der.png`, `evidencias/*`
- [ ] Diagrama; execução do robô (leve/médio/pesado) salva; capturas da interface; EXPLAIN das consultas; commit.

### Task 8: Artigo SBC (8 páginas)
**Files:** `artigo/build_artigo.py` → `artigo/Artigo_Frota_Caminhoes_Tema28.docx`
- [ ] Gerar a partir do modelo; renderizar; exatamente 8 páginas; números conferidos com evidências; commit.

### Task 9: Repositório
- [ ] Preservar `main` antiga em `versao-postgresql`; substituir `main`; push; README com passo a passo para Windows.
