# Frota de Empresa — Projeto de Banco de Dados (Tema 28)

Artigo: `artigo/Artigo_Frota_Empresa_Tema28.docx` (modelo SBC).

Banco de dados em **PostgreSQL 16** para gestão de frota empresarial: veículos, motoristas, viagens,
abastecimentos, multas e manutenções. O foco é responder, sem ambiguidade, **quem estava dirigindo
cada veículo em cada instante**. A notificação de multa chega com placa e horário, e a empresa tem
30 dias para indicar o condutor (CTB, art. 257, §7º); se não indica, paga uma nova multa de valor
dobrado (§8º).

## Ideia central

```sql
periodo tstzrange GENERATED ALWAYS AS (tstzrange(saida, chegada, '[)')) STORED,
CONSTRAINT ex_viagem_veiculo   EXCLUDE USING gist (veiculo_id   WITH =, periodo WITH &&),
CONSTRAINT ex_viagem_motorista EXCLUDE USING gist (motorista_id WITH =, periodo WITH &&)
```

Um veículo nunca está em duas viagens ao mesmo tempo e um motorista nunca dirige dois veículos ao
mesmo tempo. Por isso, dado `(placa, instante)`, existe **no máximo uma** viagem, e um gatilho
preenche o condutor da multa sozinho. O índice GiST criado pela restrição faz essa busca em ~0,02 ms.

## Estrutura

```
sql/
  01_schema.sql          domínios, ENUMs, 6 tabelas, CHECK/FK/UNIQUE/EXCLUDE
  02_regras.sql          gatilhos: CNH, tanque, combustível, odômetro, manutenção, condutor da multa
  03_indices_views.sql   índices (B-tree composto, parcial) e visões gerenciais
  04_carga.sql           carga dos CSVs com gatilhos ativos
  08_consultas.sql       7 consultas gerenciais (fila de multas, consumo, revisões, custo/km...)
dados/
  gerar_dados.py         gerador sintético reprodutível (semente 28) com anomalias plantadas
  gabarito.json          o que foi plantado: usado para validar as consultas
testes/
  05_testes.sql          35 testes automatizados (tipos, restrições, gatilhos), tudo em ROLLBACK
  06_demo_restricoes.sql sessão demonstrativa com as mensagens reais do PostgreSQL
  07_benchmark_indices.py EXPLAIN ANALYZE com e sem cada índice (15 execuções, mediana)
  09_concorrencia.py     duas sessões simultâneas: EXCLUDE x gatilho
evidencias/
  resultado_testes.csv   resultado de cada teste (esperado, obtido, SQLSTATE, restrição)
  benchmark_indices.json tempos, planos, blocos lidos e tamanho dos índices
  logs/                  saída bruta do psql de cada etapa
  planos/                planos de execução (EXPLAIN) de cada cenário
  figuras/               diagramas, gráfico e capturas usadas no artigo
  gerar_figuras.py       gera as figuras a partir dos logs (sem editar o conteúdo)
artigo/
  build_artigo.py        monta o artigo no modelo SBC a partir das evidências
executar_tudo.sh         recria tudo do zero
```

## Como reproduzir

Requisitos: PostgreSQL 16+, `psql`, Python 3 com `psycopg2-binary`, `matplotlib` e `pillow`;
Graphviz (`dot`) apenas para redesenhar os diagramas.

```bash
export PGHOST=localhost PGUSER=postgres PGPASSWORD=sua_senha
./executar_tudo.sh
```

O script cria o banco `frota_db`, gera os dados, aplica o esquema, carrega, roda os 35 testes,
a sessão demonstrativa, o benchmark de índices, o teste de concorrência e as consultas, e grava
tudo em `evidencias/`.

## Resultados (última execução)

| Verificação | Resultado |
|---|---|
| Testes automatizados (tipos, restrições, gatilhos) | **35 / 35 aprovados** |
| Controle negativo (expectativas erradas de propósito) | 2 / 2 corretamente reprovados |
| Carga com todas as regras ativas | 98.427 viagens, 17.939 abastecimentos, 787 multas, 859 manutenções |
| Multas com condutor identificado automaticamente | 746 de 787 (94,8%) |
| Multas sem condutor x plantadas fora de viagem | 41 x 41 |
| Veículos com alerta de consumo x plantados | 3 x 3 (sem falso positivo) |
| Identificar o condutor de uma multa | 16,8 ms sem índice → 0,025 ms com GiST |
| Identificar o condutor de todas as multas | 76,5 ms → 11,5 ms |
| Concorrência: EXCLUDE | sessão B bloqueia e é recusada (23P01) |
| Concorrência: gatilho de odômetro | falhava; corrigido com `FOR UPDATE` e reverificado |

Os tempos variam entre execuções e máquinas; a ordem de grandeza das diferenças se mantém.

## Observação sobre os dados

Todos os dados são **sintéticos**: nomes, CPFs (válidos pelo algoritmo, mas gerados aleatoriamente),
placas e eventos são fictícios. As anomalias foram inseridas de propósito e estão descritas em
`dados/gabarito.json`.
