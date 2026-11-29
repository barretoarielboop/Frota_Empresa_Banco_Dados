# Achados durante o desenvolvimento (com evidência)

Todos medidos em 28/11/2026, MySQL 8.0.46, mesma máquina.

## 1. Carga inicial quadrática (achado na carga dos dados)
- **Sintoma:** carregar 87.764 viagens levou **336 s**.
- **Causa:** a conferência de sobreposição contava todas as viagens anteriores do caminhão
  (`saida < fim_novo AND fim > saida_nova`): a cada nova viagem, a agenda inteira era varrida.
- **Correção:** como as viagens gravadas nunca se sobrepõem, basta conferir a última viagem que
  começou antes do fim da nova (`ORDER BY saida DESC LIMIT 1` no índice `(caminhao_id, saida, fim)`).
- **Depois:** **23 s** (≈14×). Os 34 testes de banco continuaram passando.

## 2. Odômetro em lançamento retroativo (achado pelo robô, etapa Carga)
- **Sintoma:** primeira execução do robô (leve): **17 violações de regra** (8 em viagens, 9 em
  abastecimentos) e **534 erros 1690** ("BIGINT UNSIGNED value is out of range") no relatório de
  consumo. Exemplo real: abastecimento às 03h55 com 358.755 km gravado depois de um às 04h10
  com 358.537 km.
- **Causa:** os gatilhos conferiam o odômetro só contra o registro ANTERIOR, nunca contra o
  SEGUINTE; dois usuários lançando ao mesmo tempo produziam registros "no meio" do histórico.
- **Correção:** gatilhos passaram a conferir também o sucessor; a visão de consumo usa subtração
  com sinal. Testes `test_viagem_retroativa_*` e `test_abastecimento_retroativo_*` falhavam antes
  da correção e passam depois.
- **Depois:** 0 violações e 0 erros inesperados em todas as intensidades.

## 3. Gargalos sob carga pesada (achado pelo robô, intensidade pesado)
| Medida (40 usuários, 88.102 viagens) | Antes | Depois |
|---|---|---|
| Vazão | 254,5 op/s | 440,6 op/s |
| Latência p95 | 553,3 ms | 192,4 ms |
| Painel (média) | 258,0 ms | 32,7 ms |
| Abastecer (média) | 138,9 ms | 52,2 ms |
| Nota do robô | 96 | 100 |
- **Correções:** índice `idx_viagem_andamento (chegada)` (painel: 11 ms → 0,23 ms isolado);
  índice de cobertura `idx_abast_cobertura`; consulta do robô para o último odômetro usando
  `ORDER BY ... LIMIT 1`.
- **Permanece:** o relatório de consumo (função de janela sobre todo o histórico) leva ~56 ms
  isolado e ~1,2 s sob 40 usuários. Recomendação: tabela de resumo mensal ou cache na API.
- Relatórios: `robo_pesado_antes_indices.json` e `robo_pesado.json`.

## 4. Comportamento do MySQL observado
- Comparação `c = REPEAT(LEFT(c,1), 11)` dentro de função armazenada retornou verdadeiro para
  textos diferentes no 8.0.46; trocada por `CHAR_LENGTH(REPLACE(c, LEFT(c,1), '')) = 0`.
- O otimizador não usa o índice da fila de multas quando a maior parte da tabela atende ao filtro
  (no banco de teste, 76% das multas ficam abertas pela própria carga); no banco real (35 de 881
  abertas) usa o índice e lê 6 linhas.
