-- =====================================================================
-- 03_views_indices.sql — índices de apoio às consultas e visões gerenciais
-- Obs.: o InnoDB cria sozinho um índice para cada chave estrangeira; os
-- índices compostos abaixo (que começam pela mesma coluna) o substituem.
-- =====================================================================

-- agenda do caminhão e do motorista (gatilho de sobreposição, identificação do condutor)
CREATE INDEX idx_viagem_cam_periodo ON viagem (caminhao_id, saida, fim);
CREATE INDEX idx_viagem_mot_periodo ON viagem (motorista_id, saida, fim);
-- viagens em andamento (painel): poucas linhas com chegada NULL
CREATE INDEX idx_viagem_andamento   ON viagem (chegada);
-- histórico de abastecimentos por caminhão; "cobre" as colunas do relatório de consumo
CREATE INDEX idx_abast_cobertura    ON abastecimento (caminhao_id, data_hora, combustivel, km_odometro, litros);
-- fila de multas por situação e prazo (MySQL não tem índice parcial: a coluna
-- situacao vem primeiro e faz o papel do filtro "só abertas")
CREATE INDEX idx_multa_sit_prazo    ON multa (situacao, prazo_indicacao);
CREATE INDEX idx_multa_mot_data     ON multa (motorista_id, data_hora_infracao);
-- manutenções por caminhão
CREATE INDEX idx_manut_cam_data     ON manutencao (caminhao_id, data_entrada);

-- ---------------------------------------------------------------------
-- Odômetro atual de cada caminhão
-- ---------------------------------------------------------------------
CREATE VIEW vw_km_atual AS
SELECT c.caminhao_id, c.placa,
       GREATEST(COALESCE((SELECT MAX(v.km_chegada) FROM viagem v WHERE v.caminhao_id = c.caminhao_id), 0),
                COALESCE((SELECT MAX(v.km_saida)   FROM viagem v WHERE v.caminhao_id = c.caminhao_id), 0)) AS km_atual
  FROM caminhao c;

-- ---------------------------------------------------------------------
-- Multas abertas, com prazo de indicação e condutor
-- ---------------------------------------------------------------------
CREATE VIEW vw_multas_abertas AS
SELECT mu.multa_id, mu.auto_infracao, c.placa, mu.data_hora_infracao, mu.descricao, mu.gravidade,
       mu.valor, mu.pontos, mu.data_notificacao, mu.prazo_indicacao,
       DATEDIFF(mu.prazo_indicacao, CURRENT_DATE) AS dias_restantes,
       mo.nome AS condutor, mu.condutor_auto
  FROM multa mu
  JOIN caminhao c ON c.caminhao_id = mu.caminhao_id
  LEFT JOIN motorista mo ON mo.motorista_id = mu.motorista_id
 WHERE mu.situacao = 'aberta';

-- ---------------------------------------------------------------------
-- Consumo (km/L de diesel): últimos 180 dias x histórico do próprio caminhão
-- ---------------------------------------------------------------------
CREATE VIEW vw_consumo AS
WITH ab AS (
  SELECT caminhao_id, data_hora, litros,
         -- SIGNED: evita erro de subtração sem sinal se algum dia houver odômetro fora de ordem
         CAST(km_odometro AS SIGNED) - LAG(CAST(km_odometro AS SIGNED)) OVER (PARTITION BY caminhao_id ORDER BY data_hora) AS km_trecho
    FROM abastecimento WHERE combustivel <> 'arla32'
), per AS (
  SELECT caminhao_id,
         SUM(CASE WHEN data_hora <  CURRENT_DATE - INTERVAL 180 DAY THEN km_trecho END) /
         NULLIF(SUM(CASE WHEN data_hora <  CURRENT_DATE - INTERVAL 180 DAY AND km_trecho IS NOT NULL THEN litros END), 0) AS kml_historico,
         SUM(CASE WHEN data_hora >= CURRENT_DATE - INTERVAL 180 DAY THEN km_trecho END) /
         NULLIF(SUM(CASE WHEN data_hora >= CURRENT_DATE - INTERVAL 180 DAY AND km_trecho IS NOT NULL THEN litros END), 0) AS kml_recente
    FROM ab GROUP BY caminhao_id
)
SELECT c.caminhao_id, c.placa, c.modelo,
       ROUND(p.kml_historico, 2) AS kml_historico,
       ROUND(p.kml_recente, 2)   AS kml_recente,
       ROUND(100 * (p.kml_recente - p.kml_historico) / p.kml_historico, 1) AS variacao_pct,
       CASE WHEN p.kml_recente < 0.90 * p.kml_historico THEN 'INVESTIGAR' ELSE 'normal' END AS alerta
  FROM per p JOIN caminhao c ON c.caminhao_id = p.caminhao_id;

-- ---------------------------------------------------------------------
-- Revisões preventivas vencidas por quilometragem
-- ---------------------------------------------------------------------
CREATE VIEW vw_revisao_pendente AS
SELECT c.caminhao_id, c.placa, c.modelo, k.km_atual,
       COALESCE(p.km_ult, 0)                                   AS km_ultima_preventiva,
       k.km_atual - COALESCE(p.km_ult, 0)                      AS km_desde_preventiva,
       c.intervalo_revisao_km,
       k.km_atual - COALESCE(p.km_ult, 0) - c.intervalo_revisao_km AS km_em_atraso
  FROM caminhao c
  JOIN vw_km_atual k ON k.caminhao_id = c.caminhao_id
  LEFT JOIN (SELECT caminhao_id, MAX(km_caminhao) AS km_ult FROM manutencao
              WHERE tipo = 'preventiva' GROUP BY caminhao_id) p ON p.caminhao_id = c.caminhao_id
 WHERE c.status <> 'baixado'
   AND k.km_atual - COALESCE(p.km_ult, 0) > c.intervalo_revisao_km;

-- ---------------------------------------------------------------------
-- Custo por km nos últimos 12 meses (diesel + ARLA + manutenção + multas)
-- ---------------------------------------------------------------------
CREATE VIEW vw_custo_km AS
SELECT c.caminhao_id, c.placa, c.modelo,
       COALESCE(km.km, 0)    AS km_rodados,
       COALESCE(cb.rs, 0)    AS combustivel,
       COALESCE(mn.rs, 0)    AS manutencao,
       COALESCE(mu.rs, 0)    AS multas,
       ROUND((COALESCE(cb.rs,0) + COALESCE(mn.rs,0) + COALESCE(mu.rs,0)) / NULLIF(km.km, 0), 3) AS custo_por_km
  FROM caminhao c
  LEFT JOIN (SELECT caminhao_id, SUM(km_chegada - km_saida) km FROM viagem
              WHERE saida >= CURRENT_DATE - INTERVAL 12 MONTH AND km_chegada IS NOT NULL GROUP BY caminhao_id) km
         ON km.caminhao_id = c.caminhao_id
  LEFT JOIN (SELECT caminhao_id, SUM(valor_total) rs FROM abastecimento
              WHERE data_hora >= CURRENT_DATE - INTERVAL 12 MONTH GROUP BY caminhao_id) cb ON cb.caminhao_id = c.caminhao_id
  LEFT JOIN (SELECT caminhao_id, SUM(custo) rs FROM manutencao
              WHERE data_entrada >= CURRENT_DATE - INTERVAL 12 MONTH GROUP BY caminhao_id) mn ON mn.caminhao_id = c.caminhao_id
  LEFT JOIN (SELECT caminhao_id, SUM(valor) rs FROM multa
              WHERE data_hora_infracao >= CURRENT_DATE - INTERVAL 12 MONTH GROUP BY caminhao_id) mu ON mu.caminhao_id = c.caminhao_id;
