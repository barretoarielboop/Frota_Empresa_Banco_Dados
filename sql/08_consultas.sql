-- =====================================================================
-- 08_consultas.sql — consultas que respondem aos problemas da frota.
-- Data de referência do relatório: 16/11/2026.
-- =====================================================================
SET search_path TO frota, public;
\pset footer off

\echo '=== C1. Fila de multas abertas: quem dirigia e quantos dias restam para indicar ==='
SELECT auto_infracao, placa, to_char(data_hora_infracao,'DD/MM/YY HH24:MI') AS infracao,
       gravidade, valor, prazo_indicacao, prazo_indicacao - DATE '2026-11-16' AS dias,
       COALESCE(condutor, '*** NÃO IDENTIFICADO ***') AS condutor
  FROM vw_multas_abertas
 ORDER BY prazo_indicacao, auto_infracao
 LIMIT 12;

\echo '=== C2. Resumo da identificação automática de condutores ==='
SELECT count(*)                                         AS multas,
       count(*) FILTER (WHERE condutor_auto)            AS identificadas,
       round(100.0 * count(*) FILTER (WHERE condutor_auto) / count(*), 1) AS pct,
       count(*) FILTER (WHERE motorista_id IS NULL)     AS sem_condutor,
       sum(2 * valor) FILTER (WHERE condutor_auto)      AS nic_evitavel_rs,
       sum(2 * valor) FILTER (WHERE motorista_id IS NULL) AS nic_em_risco_rs
  FROM multa;

\echo '=== C3. Multas sem condutor: infrações fora de qualquer viagem registrada ==='
SELECT v.placa, count(*) AS multas,
       count(*) FILTER (WHERE extract(hour FROM m.data_hora_infracao) >= 22
                           OR extract(hour FROM m.data_hora_infracao) < 5) AS madrugada,
       min(m.data_hora_infracao)::date AS primeira, max(m.data_hora_infracao)::date AS ultima
  FROM multa m JOIN veiculo v USING (veiculo_id)
 WHERE m.motorista_id IS NULL
 GROUP BY v.placa ORDER BY multas DESC, v.placa LIMIT 8;

\echo '=== C4. Ranking de pontuação dos motoristas nos últimos 12 meses ==='
SELECT mo.nome, mo.cnh_categoria AS cat, count(*) AS multas, sum(m.pontos) AS pontos,
       count(*) FILTER (WHERE m.gravidade = 'gravissima') AS gravissimas, sum(m.valor) AS valor_rs
  FROM multa m JOIN motorista mo USING (motorista_id)
 WHERE m.data_hora_infracao >= TIMESTAMPTZ '2026-11-16' - INTERVAL '12 months'
 GROUP BY mo.motorista_id, mo.nome, mo.cnh_categoria
 ORDER BY pontos DESC, multas DESC LIMIT 8;

\echo '=== C5. Queda de rendimento (km/L): últimos 6 meses x histórico do próprio veículo ==='
WITH ab AS (
  SELECT veiculo_id, data_hora, litros,
         km_odometro - lag(km_odometro) OVER (PARTITION BY veiculo_id ORDER BY data_hora) AS km_trecho
    FROM abastecimento),
per AS (
  SELECT veiculo_id,
         sum(km_trecho) FILTER (WHERE data_hora <  '2026-05-16') /
         NULLIF(sum(litros) FILTER (WHERE data_hora <  '2026-05-16' AND km_trecho IS NOT NULL),0) AS kml_hist,
         sum(km_trecho) FILTER (WHERE data_hora >= '2026-05-16') /
         NULLIF(sum(litros) FILTER (WHERE data_hora >= '2026-05-16'),0) AS kml_6m
    FROM ab GROUP BY veiculo_id)
SELECT v.placa, v.modelo, round(kml_hist,2) AS kml_historico, round(kml_6m,2) AS kml_6_meses,
       round(100 * (kml_6m - kml_hist) / kml_hist, 1) AS variacao_pct,
       CASE WHEN kml_6m < 0.90 * kml_hist THEN 'INVESTIGAR' ELSE 'normal' END AS alerta
  FROM per JOIN veiculo v USING (veiculo_id)
 ORDER BY variacao_pct LIMIT 8;

\echo '=== C6. Revisões preventivas vencidas por quilometragem ==='
SELECT placa, modelo, km_atual, km_ultima_preventiva, km_desde_preventiva,
       intervalo_revisao_km, km_em_atraso
  FROM vw_revisao_pendente ORDER BY km_em_atraso DESC;

\echo '=== C7. Custo por km nos últimos 12 meses (combustível + manutenção + multas) ==='
WITH p AS (SELECT TIMESTAMPTZ '2026-11-16' - INTERVAL '12 months' AS ini),
km   AS (SELECT veiculo_id, sum(km_chegada - km_saida) AS km FROM viagem, p WHERE saida >= p.ini GROUP BY 1),
comb AS (SELECT veiculo_id, sum(valor_total) AS rs FROM abastecimento, p WHERE data_hora >= p.ini GROUP BY 1),
man  AS (SELECT veiculo_id, sum(custo) AS rs FROM manutencao, p WHERE data_entrada >= p.ini::date GROUP BY 1),
mul  AS (SELECT veiculo_id, sum(valor) AS rs FROM multa, p WHERE data_hora_infracao >= p.ini GROUP BY 1)
SELECT v.placa, v.modelo, km.km,
       COALESCE(comb.rs,0) AS combustivel, COALESCE(man.rs,0) AS manutencao, COALESCE(mul.rs,0) AS multas,
       round((COALESCE(comb.rs,0)+COALESCE(man.rs,0)+COALESCE(mul.rs,0)) / km.km, 3) AS rs_por_km
  FROM veiculo v JOIN km USING (veiculo_id)
  LEFT JOIN comb USING (veiculo_id) LEFT JOIN man USING (veiculo_id) LEFT JOIN mul USING (veiculo_id)
 ORDER BY rs_por_km DESC LIMIT 8;
