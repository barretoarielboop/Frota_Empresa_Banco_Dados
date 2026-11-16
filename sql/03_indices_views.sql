-- =====================================================================
-- 03_indices_views.sql — índices de apoio e visões gerenciais
-- Observação: o PostgreSQL cria índice automaticamente apenas para
-- PRIMARY KEY, UNIQUE e EXCLUDE. Chaves estrangeiras NÃO ganham índice.
-- =====================================================================
SET search_path TO frota, public;

-- Histórico de viagens por veículo (gatilho de odômetro, relatórios mensais)
CREATE INDEX idx_viagem_veiculo_saida ON viagem (veiculo_id, saida);
-- Histórico de abastecimentos por veículo (consumo km/L, gatilho de odômetro)
CREATE INDEX idx_abast_veiculo_data   ON abastecimento (veiculo_id, data_hora);
CREATE INDEX idx_abast_motorista      ON abastecimento (motorista_id);
-- Multas: FKs e índice PARCIAL só das multas ainda abertas (fila de trabalho)
CREATE INDEX idx_multa_veiculo        ON multa (veiculo_id);
CREATE INDEX idx_multa_motorista      ON multa (motorista_id, data_hora_infracao);
CREATE INDEX idx_multa_aberta_prazo   ON multa (prazo_indicacao) WHERE situacao = 'aberta';
-- Manutenções por veículo
CREATE INDEX idx_manut_veiculo        ON manutencao (veiculo_id, data_entrada);

-- ---------------------------------------------------------------------
-- Visões
-- ---------------------------------------------------------------------
-- Odômetro atual de cada veículo
CREATE VIEW vw_km_atual AS
SELECT v.veiculo_id, v.placa,
       COALESCE(MAX(vg.km_chegada), 0) AS km_atual
  FROM veiculo v LEFT JOIN viagem vg USING (veiculo_id)
 GROUP BY v.veiculo_id, v.placa;

-- Revisões preventivas vencidas por quilometragem
CREATE VIEW vw_revisao_pendente AS
SELECT v.placa, v.modelo, k.km_atual,
       COALESCE(p.km_ult_prev, 0)                    AS km_ultima_preventiva,
       k.km_atual - COALESCE(p.km_ult_prev, 0)       AS km_desde_preventiva,
       v.intervalo_revisao_km,
       k.km_atual - COALESCE(p.km_ult_prev, 0) - v.intervalo_revisao_km AS km_em_atraso
  FROM veiculo v
  JOIN vw_km_atual k USING (veiculo_id)
  LEFT JOIN (SELECT veiculo_id, MAX(km_veiculo) AS km_ult_prev
               FROM manutencao WHERE tipo = 'preventiva'
              GROUP BY veiculo_id) p USING (veiculo_id)
 WHERE v.situacao <> 'baixado'
   AND k.km_atual - COALESCE(p.km_ult_prev, 0) > v.intervalo_revisao_km;

-- Fila de multas abertas com prazo de indicação
CREATE VIEW vw_multas_abertas AS
SELECT mu.auto_infracao, v.placa, mu.data_hora_infracao, mu.descricao,
       mu.gravidade, mu.valor, mu.pontos, mu.data_notificacao, mu.prazo_indicacao,
       mu.prazo_indicacao - CURRENT_DATE AS dias_restantes,
       mo.nome AS condutor, mu.condutor_auto
  FROM multa mu
  JOIN veiculo v USING (veiculo_id)
  LEFT JOIN motorista mo USING (motorista_id)
 WHERE mu.situacao = 'aberta';
