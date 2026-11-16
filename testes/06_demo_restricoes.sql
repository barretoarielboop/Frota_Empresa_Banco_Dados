-- 06_demo_restricoes.sql — sessão demonstrativa (capturas de tela).
-- Mostra as mensagens reais do PostgreSQL. Tudo é desfeito no ROLLBACK.
SET search_path TO frota, public;
\set ECHO queries
\set ON_ERROR_ROLLBACK on
BEGIN;
-- Cenário: Fiat Strada TST1A00 em viagem com Ana das 08h às 12h de 10/11/2026
INSERT INTO veiculo (placa,renavam,marca,modelo,ano_fabricacao,combustivel,capacidade_tanque,categoria_exigida,data_aquisicao)
VALUES ('TST1A00','90000000001','Fiat','Strada',2022,'flex',50,'B','2024-01-10'),
       ('TST2B00','90000000002','Mercedes-Benz','Accelo 1017',2022,'diesel',150,'C','2024-01-10');
INSERT INTO motorista (nome,cpf,cnh_numero,cnh_categoria,cnh_validade,data_admissao)
VALUES ('Ana Teste','94580730224','80000000001','B','2029-05-01','2024-01-01'),
       ('Beto Teste','03642621252','80000000003','C','2029-05-01','2024-01-01');
INSERT INTO viagem (veiculo_id,motorista_id,saida,chegada,km_saida,km_chegada,origem,destino)
SELECT v.veiculo_id, m.motorista_id, '2026-11-10 08:00-03','2026-11-10 12:00-03',1000,1100,'Aracaju','Lagarto'
  FROM veiculo v, motorista m WHERE v.placa='TST1A00' AND m.nome='Ana Teste';

-- (1) Beto tenta usar o mesmo carro às 10h — o veículo já está em viagem
INSERT INTO viagem (veiculo_id,motorista_id,saida,chegada,km_saida,km_chegada,origem,destino)
SELECT v.veiculo_id, m.motorista_id, '2026-11-10 10:00-03','2026-11-10 14:00-03',1100,1180,'Aracaju','Itabaiana'
  FROM veiculo v, motorista m WHERE v.placa='TST1A00' AND m.nome='Beto Teste';

-- (2) Ana (CNH B) tenta dirigir o caminhão que exige categoria C
INSERT INTO viagem (veiculo_id,motorista_id,saida,chegada,km_saida,km_chegada,origem,destino)
SELECT v.veiculo_id, m.motorista_id, '2026-11-12 08:00-03','2026-11-12 10:00-03',0,80,'Aracaju','Estância'
  FROM veiculo v, motorista m WHERE v.placa='TST2B00' AND m.nome='Ana Teste';

-- (3) Abastecimento de 60 L num tanque de 50 L
INSERT INTO abastecimento (veiculo_id,motorista_id,data_hora,combustivel,litros,preco_litro,km_odometro,posto)
SELECT v.veiculo_id, m.motorista_id, '2026-11-10 12:10-03','gasolina',60,5.899,1100,'Posto Atalaia'
  FROM veiculo v, motorista m WHERE v.placa='TST1A00' AND m.nome='Ana Teste';

-- (4) Chega a notificação: placa TST1A00, 10/11/2026 às 10h30. Quem dirigia?
INSERT INTO multa (auto_infracao,veiculo_id,data_hora_infracao,enquadramento,descricao,gravidade,data_notificacao)
SELECT 'SE260099999', veiculo_id, '2026-11-10 10:30-03','CTB art. 218, I',
       'Velocidade até 20% acima','media','2026-11-13' FROM veiculo WHERE placa='TST1A00';
SELECT m.auto_infracao, mo.nome AS condutor, m.condutor_auto, m.valor, m.pontos, m.prazo_indicacao
  FROM multa m JOIN motorista mo USING (motorista_id) WHERE m.auto_infracao='SE260099999';
ROLLBACK;
