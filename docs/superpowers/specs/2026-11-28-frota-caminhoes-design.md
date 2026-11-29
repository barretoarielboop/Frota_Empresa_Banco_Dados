# Projeto — Sistema de Gestão de Frota de Caminhões (Tema 28)

## Intenção
Trabalho da disciplina de Banco de Dados (Tema 28 — Frota de Empresa: viagens, abastecimento,
multas e manutenção). Uma transportadora com frota de **caminhões** perde dinheiro porque não sabe
com certeza quem dirigia cada caminhão (multas chegam semanas depois só com placa e horário; sem
indicar o condutor em 30 dias a empresa paga multa extra de 2×), não confere combustível contra
quilometragem e esquece revisões. O sistema resolve isso e serve de base para o artigo SBC, que
precisa de evidências testadas.

## Objetivos
1. Diagrama ER bonito → banco no MySQL 8.0 do usuário.
2. API (Python/FastAPI) + front-end (HTML/CSS/JS puro, servido pela API) para o gestor da frota.
3. **Robô de testes**: botão no sistema que testa integridade, regras, concorrência e carga, e
   devolve um relatório com nota.
4. Artigo no modelo SBC (8 páginas) com evidências reais.

## Fora do escopo
Login/perfis de usuário, publicação na nuvem, app de celular, integração com GPS.

## O que seria um fracasso mesmo funcionando
- Robô que suja ou apaga os dados reais.
- Testes que sempre passam (sem controle negativo).
- Afirmações no artigo sem teste executado.

## Restrições
- MySQL 8.0.47 local (Windows provável); Python 3 instalado.
- MySQL não tem restrição EXCLUDE: a regra de não sobreposição vira gatilho.
- Rodar com poucos comandos: `pip install -r requirements.txt`, script de criação, `uvicorn`.

## Abordagens consideradas (regra "caminhão/motorista em uma viagem por vez")
| Abordagem | Prós | Contras |
|---|---|---|
| **A. Gatilho BEFORE INSERT/UPDATE + `SELECT ... FOR UPDATE` nas linhas do caminhão e do motorista** (escolhida) | Regra no banco, vale para qualquer cliente; a trava serializa só o mesmo caminhão | Exige cuidado com concorrência — exatamente o que o robô prova |
| B. Tabela de "slots" por hora com UNIQUE | Declarativa | Granularidade grosseira (perde viagens de 20 min), tabela enorme |
| C. Checar só na API | Simples | Qualquer outro cliente burla; corrida entre requisições (o robô mostraria a falha) |

## Banco (MySQL 8.0, InnoDB, utf8mb4)
Tabelas:
- `caminhao` — placa (UNIQUE + CHECK REGEXP antigo/Mercosul), renavam, marca, modelo, ano,
  tipo (ENUM toco/truck/cavalo/bitrem), capacidade_tanque_l, carga_max_kg, categoria_cnh_exigida
  (ENUM C/D/E), intervalo_revisao_km, status (ativo/em_manutencao/baixado).
- `motorista` — nome, cpf (UNIQUE + validação de dígitos em gatilho), cnh_numero, cnh_categoria
  (ENUM ordenado C<D<E), cnh_validade, ativo.
- `viagem` — caminhão, motorista, saída, chegada (NULL = em andamento), km_saida, km_chegada,
  origem, destino, carga_kg.
- `abastecimento` — caminhão, motorista, data_hora, litros, preço/litro, valor_total (coluna
  gerada), km_odometro, posto. Só diesel (S10/S500) + ARLA 32 opcional.
- `multa` — auto de infração (UNIQUE), caminhão, motorista (NULL = não identificado), data_hora,
  enquadramento, gravidade, valor e pontos (gerados pela gravidade, CTB arts. 258/259), data de
  notificação, prazo de indicação (gerado: +30 dias), situação.
- `manutencao` — caminhão, tipo (preventiva/corretiva), entrada, saída, km, descrição, oficina, custo.
- `robo_execucao` — histórico das execuções do robô (data, intensidade, nota, relatório JSON).

Regras (gatilhos com `SIGNAL SQLSTATE '45000'`): sem sobreposição de viagens por caminhão e por
motorista (com trava de linha); CNH válida e de categoria suficiente; carga ≤ capacidade;
odômetro nunca regride; abastecimento ≤ tanque; caminhão em manutenção não viaja; condutor da
multa preenchido automaticamente pela viagem que contém o instante da infração.
Visões: multas abertas com prazo, consumo km/L por caminhão, revisões vencidas, custo por km.
Índices compostos ligados a consultas medidas. Horários em DATETIME no horário local (decisão
documentada; MySQL DATETIME não guarda fuso).

## Dados
Gerador Python com semente fixa: ~40 caminhões, ~70 motoristas, 3 anos de operação, com
anomalias plantadas e gabarito (multas fora de viagem, consumo inflado, revisão esquecida),
para validar consultas e o artigo.

## API (FastAPI + PyMySQL)
- CRUD/listagens: caminhões, motoristas, viagens, abastecimentos, multas, manutenções.
- Painel: indicadores (frota ativa, viagens em andamento, multas a vencer, revisões vencidas,
  custo/km), alertas de consumo.
- `POST /api/robo/executar?intensidade=leve|medio|pesado` e `GET /api/robo/historico`.
- Erros dos gatilhos viram mensagens legíveis no front-end.

## Front-end
Página única, abas: Painel · Caminhões · Motoristas · Viagens · Abastecimentos · Multas ·
Manutenções · **Robô de Testes**. Formulários de cadastro mostram a recusa do banco quando uma
regra é violada (ex.: caminhão já em viagem).

## Robô de testes
Roda sempre num banco separado `frota_teste`, recriado do zero com dados de semente a cada
execução — nunca toca o banco `frota`. Etapas:
1. **Integridade** — ~30 casos válidos/inválidos (tipos, CHECK, UNIQUE, FK, gatilhos), cada um
   com resultado esperado; inclui controle negativo.
2. **Concorrência** — N usuários virtuais tentam reservar o MESMO caminhão no mesmo horário ao
   mesmo tempo (esperado: exatamente 1 sucesso); corrida de odômetro.
3. **Carga** — K usuários virtuais por T segundos com operações mistas (cadastrar viagem,
   abastecer, consultar painel, identificar condutor): vazão (op/s), latência p50/p95/p99,
   erros inesperados.
4. **Consultas e índices** — tempo das consultas críticas e se o `EXPLAIN` usa o índice.
Resultado: nota 0–100 (pesos por etapa), semáforo por etapa, detalhes de cada caso, salvo em
`robo_execucao` e exibido na aba. Intensidade leve/médio/pesado ajusta N, K e T.

## Repositório
Novo projeto substitui a branch `main` de barretoarielboop/Frota_Empresa_Banco_Dados; a versão
PostgreSQL fica preservada na branch `versao-postgresql`.

## Artigo
Modelo SBC fornecido, 8 páginas: problema, solução (diagrama + arquitetura), decisões, testes
(robô e casos), resultados de carga/concorrência/índices, conclusão, declaração de IA.

## Decisões deixadas ao construtor (marcadas como escolhas minhas)
Nomes de colunas, pesos da nota do robô, quantidades exatas de dados, estilo visual da interface,
estrutura de pastas.
