-- =====================================================================
-- 05_testes.sql — bateria automatizada de testes de tipos, restrições
-- e regras de negócio. Tudo roda dentro de UMA transação desfeita no
-- final (ROLLBACK): o banco não é alterado. Cada teste roda numa
-- subtransação própria; o resultado é gravado em testes.resultado e
-- exportado para evidencias/resultado_testes.csv.
-- Executar da raiz:  psql -d frota_db -f testes/05_testes.sql
-- =====================================================================
\set ON_ERROR_STOP on
SET search_path TO frota, public;
BEGIN;

CREATE SCHEMA testes;
CREATE TABLE testes.resultado (
  id text, categoria text, descricao text, esperado text,
  obtido text, sqlstate text, restricao text, mensagem text, passou boolean);

-- p_esperado: 'ERRO <sqlstate> [restrição]'  ou  valor textual esperado
CREATE SEQUENCE testes.seq;
CREATE FUNCTION testes.rodar(p_cat text, p_desc text, p_sql text, p_esperado text)
RETURNS void LANGUAGE plpgsql AS $$
DECLARE v text; st text := '00000'; msg text := ''; cons text := ''; ok boolean;
        exp_st text; exp_cons text;
        p_id text := 'T' || lpad(nextval('testes.seq')::text, 2, '0');
BEGIN
  BEGIN
    IF p_esperado LIKE 'ERRO%' THEN EXECUTE p_sql; ELSE EXECUTE p_sql INTO v; END IF;
    msg := COALESCE(v, 'NULL');
    RAISE EXCEPTION 'desfaz' USING ERRCODE = 'ZZ000';   -- desfaz efeitos do teste
  EXCEPTION WHEN OTHERS THEN
    IF SQLSTATE <> 'ZZ000' THEN
      GET STACKED DIAGNOSTICS st = RETURNED_SQLSTATE, msg = MESSAGE_TEXT, cons = CONSTRAINT_NAME;
    END IF;
  END;
  IF p_esperado LIKE 'ERRO%' THEN
    exp_st   := split_part(p_esperado, ' ', 2);
    exp_cons := split_part(p_esperado, ' ', 3);
    ok := st = exp_st AND (exp_cons = '' OR cons = exp_cons);
  ELSE
    ok := st = '00000' AND v = p_esperado;
  END IF;
  INSERT INTO testes.resultado VALUES
    (p_id, p_cat, p_desc, p_esperado,
     CASE WHEN st = '00000' THEN COALESCE(v,'NULL') ELSE 'ERRO ' || st || COALESCE(NULLIF(' ' || cons, ' '), '') END,
     st, cons, msg, ok);
END $$;

-- ------------------------------------------------------------- fixtures
INSERT INTO veiculo (placa,renavam,marca,modelo,ano_fabricacao,combustivel,capacidade_tanque,categoria_exigida,data_aquisicao) VALUES
 ('TST1A00','90000000001','Fiat','Strada (teste)',2022,'flex',50,'B','2024-01-10'),
 ('TST2B00','90000000002','Mercedes-Benz','Accelo (teste)',2022,'diesel',150,'C','2024-01-10'),
 ('TST3C00','90000000003','Renault','Kwid (teste)',2022,'flex',38,'B','2024-01-10'),
 ('TST4D00','90000000004','Fiat','Strada (teste)',2022,'flex',50,'B','2024-01-10');
INSERT INTO motorista (nome,cpf,cnh_numero,cnh_categoria,cnh_validade,data_admissao) VALUES
 ('Teste Válido B','94580730224','80000000001','B','2029-05-01','2024-01-01'),
 ('Teste CNH Vencida','15736819384','80000000002','C','2026-10-01','2024-01-01'),
 ('Teste Cat C','03642621252','80000000003','C','2029-05-01','2024-01-01');
INSERT INTO viagem (veiculo_id,motorista_id,saida,chegada,km_saida,km_chegada,origem,destino)
SELECT v.veiculo_id, m.motorista_id, '2026-11-10 08:00-03','2026-11-10 12:00-03',1000,1100,'Aracaju','Lagarto'
  FROM veiculo v, motorista m WHERE v.placa='TST1A00' AND m.nome='Teste Válido B';
INSERT INTO manutencao (veiculo_id,tipo,data_entrada,km_veiculo,descricao,oficina)
SELECT veiculo_id,'corretiva','2026-11-14',500,'Reparo (teste)','Oficina Teste' FROM veiculo WHERE placa='TST4D00';

-- atalhos para os testes
CREATE FUNCTION testes.v(p text) RETURNS int LANGUAGE sql AS $$ SELECT veiculo_id FROM frota.veiculo WHERE placa=p $$;
CREATE FUNCTION testes.m(n text) RETURNS int LANGUAGE sql AS $$ SELECT motorista_id FROM frota.motorista WHERE nome=n $$;

-- ------------------------------------------------------------- TIPOS E DOMÍNIOS
SELECT testes.rodar('Tipos','Placa fora do padrão rejeitada pelo domínio placa_t',
 $q$INSERT INTO veiculo (placa,renavam,marca,modelo,ano_fabricacao,combustivel,capacidade_tanque,categoria_exigida,data_aquisicao)
    VALUES ('AB12345','90000000009','X','Y',2022,'flex',50,'B','2024-01-01')$q$, 'ERRO 23514 placa_t_check');
SELECT testes.rodar('Tipos','Placa no padrão Mercosul aceita',
 $q$INSERT INTO veiculo (placa,renavam,marca,modelo,ano_fabricacao,combustivel,capacidade_tanque,categoria_exigida,data_aquisicao)
    VALUES ('RIO2A18','90000000010','X','Y',2022,'flex',50,'B','2024-01-01') RETURNING placa$q$, 'RIO2A18');
SELECT testes.rodar('Tipos','CPF com dígito verificador inválido rejeitado (cpf_t)',
 $q$INSERT INTO motorista (nome,cpf,cnh_numero,cnh_categoria,cnh_validade,data_admissao)
    VALUES ('X','52998224726','80000000009','B','2029-01-01','2024-01-01')$q$, 'ERRO 23514 cpf_t_check');
SELECT testes.rodar('Tipos','CPF com 11 dígitos iguais rejeitado',
 $q$INSERT INTO motorista (nome,cpf,cnh_numero,cnh_categoria,cnh_validade,data_admissao)
    VALUES ('X','11111111111','80000000009','B','2029-01-01','2024-01-01')$q$, 'ERRO 23514 cpf_t_check');
SELECT testes.rodar('Tipos','numeric(7,2) arredonda litros para 2 casas',
 $q$INSERT INTO abastecimento (veiculo_id,motorista_id,data_hora,combustivel,litros,preco_litro,km_odometro,posto)
    VALUES (testes.v('TST1A00'),testes.m('Teste Válido B'),'2026-11-10 12:10-03','gasolina',40.456,5.899,1100,'P')
    RETURNING litros$q$, '40.46');
SELECT testes.rodar('Tipos','ENUM rejeita combustível inexistente',
 $q$INSERT INTO abastecimento (veiculo_id,motorista_id,data_hora,combustivel,litros,preco_litro,km_odometro,posto)
    VALUES (testes.v('TST1A00'),testes.m('Teste Válido B'),'2026-11-10 12:10-03','querosene',40,5.899,1100,'P')$q$, 'ERRO 22P02');
SELECT testes.rodar('Tipos','Coluna gerada valor_total = round(litros × preço, 2)',
 $q$INSERT INTO abastecimento (veiculo_id,motorista_id,data_hora,combustivel,litros,preco_litro,km_odometro,posto)
    VALUES (testes.v('TST1A00'),testes.m('Teste Válido B'),'2026-11-10 12:10-03','gasolina',40,5.899,1100,'P')
    RETURNING valor_total$q$, '235.96');
SELECT testes.rodar('Tipos','Coluna gerada não aceita valor informado manualmente',
 $q$INSERT INTO abastecimento (veiculo_id,motorista_id,data_hora,combustivel,litros,preco_litro,km_odometro,posto,valor_total)
    VALUES (testes.v('TST1A00'),testes.m('Teste Válido B'),'2026-11-10 12:10-03','gasolina',40,5.899,1100,'P',1.00)$q$, 'ERRO 428C9');
SELECT testes.rodar('Tipos','prazo_indicacao calculado como notificação + 30 dias',
 $q$INSERT INTO multa (auto_infracao,veiculo_id,data_hora_infracao,enquadramento,descricao,gravidade,data_notificacao)
    VALUES ('TST0001',testes.v('TST1A00'),'2026-11-10 09:00-03','CTB art. 218, I','teste','media','2026-11-13')
    RETURNING prazo_indicacao::text$q$, '2026-12-13');
SELECT testes.rodar('Tipos','Valor e pontos derivados da gravidade (gravíssima, fator 3)',
 $q$INSERT INTO multa (auto_infracao,veiculo_id,data_hora_infracao,enquadramento,descricao,gravidade,fator,data_notificacao)
    VALUES ('TST0002',testes.v('TST1A00'),'2026-11-10 09:00-03','CTB art. 218, III','teste','gravissima',3,'2026-11-13')
    RETURNING valor || ' / ' || pontos$q$, '880.41 / 7');
SELECT testes.rodar('Tipos','ENUM ordenado: CNH D habilita veículo que exige C',
 $q$SELECT ('D'::categoria_cnh >= 'C'::categoria_cnh)::text$q$, 'true');
SELECT testes.rodar('Tipos','timestamptz guarda o instante absoluto (10h30 -03 = 13h30 UTC)',
 $q$SELECT ('2026-11-10 10:30-03'::timestamptz = '2026-11-10 13:30+00'::timestamptz)::text$q$, 'true');

-- ------------------------------------------------------------- RESTRIÇÕES DECLARATIVAS
SELECT testes.rodar('Restrições','UNIQUE: placa duplicada rejeitada',
 $q$INSERT INTO veiculo (placa,renavam,marca,modelo,ano_fabricacao,combustivel,capacidade_tanque,categoria_exigida,data_aquisicao)
    VALUES ('TST1A00','90000000011','X','Y',2022,'flex',50,'B','2024-01-01')$q$, 'ERRO 23505 uq_veiculo_placa');
SELECT testes.rodar('Restrições','FOREIGN KEY: viagem com veículo inexistente',
 $q$INSERT INTO viagem (veiculo_id,motorista_id,saida,chegada,km_saida,km_chegada,origem,destino)
    VALUES (99999,testes.m('Teste Válido B'),'2026-11-12 08:00-03','2026-11-12 09:00-03',0,10,'A','B')$q$, 'ERRO 23503 viagem_veiculo_id_fkey');
SELECT testes.rodar('Restrições','NOT NULL: viagem sem motorista',
 $q$INSERT INTO viagem (veiculo_id,motorista_id,saida,chegada,km_saida,km_chegada,origem,destino)
    VALUES (testes.v('TST1A00'),NULL,'2026-11-12 08:00-03','2026-11-12 09:00-03',1100,1110,'A','B')$q$, 'ERRO 23502');
SELECT testes.rodar('Restrições','CHECK: chegada anterior à saída',
 $q$INSERT INTO viagem (veiculo_id,motorista_id,saida,chegada,km_saida,km_chegada,origem,destino)
    VALUES (testes.v('TST1A00'),testes.m('Teste Válido B'),'2026-11-12 10:00-03','2026-11-12 09:00-03',1100,1110,'A','B')$q$, 'ERRO 23514 ck_viagem_tempo');
SELECT testes.rodar('Restrições','CHECK: km de chegada menor que km de saída',
 $q$INSERT INTO viagem (veiculo_id,motorista_id,saida,chegada,km_saida,km_chegada,origem,destino)
    VALUES (testes.v('TST1A00'),testes.m('Teste Válido B'),'2026-11-12 08:00-03','2026-11-12 09:00-03',1100,1050,'A','B')$q$, 'ERRO 23514 ck_viagem_km');
SELECT testes.rodar('Restrições','EXCLUDE: mesmo veículo em duas viagens sobrepostas',
 $q$INSERT INTO viagem (veiculo_id,motorista_id,saida,chegada,km_saida,km_chegada,origem,destino)
    VALUES (testes.v('TST1A00'),testes.m('Teste Cat C'),'2026-11-10 10:00-03','2026-11-10 14:00-03',1100,1200,'A','B')$q$, 'ERRO 23P01 ex_viagem_veiculo');
SELECT testes.rodar('Restrições','EXCLUDE: mesmo motorista em dois veículos ao mesmo tempo',
 $q$INSERT INTO viagem (veiculo_id,motorista_id,saida,chegada,km_saida,km_chegada,origem,destino)
    VALUES (testes.v('TST3C00'),testes.m('Teste Válido B'),'2026-11-10 11:00-03','2026-11-10 13:00-03',0,50,'A','B')$q$, 'ERRO 23P01 ex_viagem_motorista');
SELECT testes.rodar('Restrições','Intervalo [saída, chegada): viagens encostadas são permitidas',
 $q$INSERT INTO viagem (veiculo_id,motorista_id,saida,chegada,km_saida,km_chegada,origem,destino)
    VALUES (testes.v('TST1A00'),testes.m('Teste Cat C'),'2026-11-10 12:00-03','2026-11-10 13:00-03',1100,1150,'A','B')
    RETURNING 'aceita'$q$, 'aceita');
SELECT testes.rodar('Restrições','CHECK: fator multiplicador só para infração gravíssima',
 $q$INSERT INTO multa (auto_infracao,veiculo_id,data_hora_infracao,enquadramento,descricao,gravidade,fator,data_notificacao)
    VALUES ('TST0003',testes.v('TST1A00'),'2026-11-10 09:00-03','CTB art. 232','teste','leve',3,'2026-11-13')$q$, 'ERRO 23514 ck_multa_fator');
SELECT testes.rodar('Restrições','CHECK: multa marcada como indicada exige condutor',
 $q$INSERT INTO multa (auto_infracao,veiculo_id,data_hora_infracao,enquadramento,descricao,gravidade,data_notificacao,situacao)
    VALUES ('TST0004',testes.v('TST1A00'),'2026-11-10 23:00-03','CTB art. 232','teste','leve','2026-11-13','indicada')$q$, 'ERRO 23514 ck_multa_indicada');
SELECT testes.rodar('Restrições','CHECK: notificação anterior à data da infração',
 $q$INSERT INTO multa (auto_infracao,veiculo_id,data_hora_infracao,enquadramento,descricao,gravidade,data_notificacao)
    VALUES ('TST0001',testes.v('TST1A00'),'2026-11-10 09:00-03','CTB art. 218, I','teste','media','2026-11-03')$q$, 'ERRO 23514 ck_multa_notif');
SELECT testes.rodar('Restrições','EXCLUDE: duas manutenções simultâneas do mesmo veículo',
 $q$INSERT INTO manutencao (veiculo_id,tipo,data_entrada,data_saida,km_veiculo,descricao,oficina)
    VALUES (testes.v('TST4D00'),'preventiva','2026-11-15','2026-11-15',500,'x','y')$q$, 'ERRO 23P01 ex_manut_veiculo');
SELECT testes.rodar('Restrições','ON DELETE RESTRICT: excluir motorista com viagens',
 $q$DELETE FROM motorista WHERE nome = 'Teste Válido B'$q$, 'ERRO 23503 viagem_motorista_id_fkey');

-- ------------------------------------------------------------- REGRAS (GATILHOS)
SELECT testes.rodar('Gatilhos','Bloqueia viagem com CNH vencida',
 $q$INSERT INTO viagem (veiculo_id,motorista_id,saida,chegada,km_saida,km_chegada,origem,destino)
    VALUES (testes.v('TST2B00'),testes.m('Teste CNH Vencida'),'2026-11-12 08:00-03','2026-11-12 10:00-03',0,80,'A','B')$q$, 'ERRO P0001');
SELECT testes.rodar('Gatilhos','Bloqueia CNH B dirigindo caminhão que exige C',
 $q$INSERT INTO viagem (veiculo_id,motorista_id,saida,chegada,km_saida,km_chegada,origem,destino)
    VALUES (testes.v('TST2B00'),testes.m('Teste Válido B'),'2026-11-12 08:00-03','2026-11-12 10:00-03',0,80,'A','B')$q$, 'ERRO P0001');
SELECT testes.rodar('Gatilhos','Manutenção aberta muda situação do veículo',
 $q$SELECT situacao::text FROM veiculo WHERE placa = 'TST4D00'$q$, 'em_manutencao');
SELECT testes.rodar('Gatilhos','Bloqueia viagem de veículo em manutenção',
 $q$INSERT INTO viagem (veiculo_id,motorista_id,saida,chegada,km_saida,km_chegada,origem,destino)
    VALUES (testes.v('TST4D00'),testes.m('Teste Cat C'),'2026-11-15 08:00-03','2026-11-15 10:00-03',500,560,'A','B')$q$, 'ERRO P0001');
SELECT testes.rodar('Gatilhos','Bloqueia odômetro regressivo entre viagens',
 $q$INSERT INTO viagem (veiculo_id,motorista_id,saida,chegada,km_saida,km_chegada,origem,destino)
    VALUES (testes.v('TST1A00'),testes.m('Teste Válido B'),'2026-11-11 08:00-03','2026-11-11 09:00-03',900,950,'A','B')$q$, 'ERRO P0001');
SELECT testes.rodar('Gatilhos','Bloqueia abastecimento maior que o tanque',
 $q$INSERT INTO abastecimento (veiculo_id,motorista_id,data_hora,combustivel,litros,preco_litro,km_odometro,posto)
    VALUES (testes.v('TST1A00'),testes.m('Teste Válido B'),'2026-11-10 12:10-03','gasolina',60,5.899,1100,'P')$q$, 'ERRO P0001');
SELECT testes.rodar('Gatilhos','Bloqueia gasolina em veículo a diesel',
 $q$INSERT INTO abastecimento (veiculo_id,motorista_id,data_hora,combustivel,litros,preco_litro,km_odometro,posto)
    VALUES (testes.v('TST2B00'),testes.m('Teste Cat C'),'2026-11-10 12:10-03','gasolina',60,5.899,10,'P')$q$, 'ERRO P0001');
SELECT testes.rodar('Gatilhos','Aceita etanol em veículo flex',
 $q$INSERT INTO abastecimento (veiculo_id,motorista_id,data_hora,combustivel,litros,preco_litro,km_odometro,posto)
    VALUES (testes.v('TST1A00'),testes.m('Teste Válido B'),'2026-11-10 12:10-03','etanol',45,3.999,1100,'P')
    RETURNING combustivel::text$q$, 'etanol');
SELECT testes.rodar('Gatilhos','Identifica automaticamente o condutor da multa',
 $q$INSERT INTO multa (auto_infracao,veiculo_id,data_hora_infracao,enquadramento,descricao,gravidade,data_notificacao)
    VALUES ('TST0005',testes.v('TST1A00'),'2026-11-10 10:30-03','CTB art. 218, I','teste','media','2026-11-13')
    RETURNING (SELECT nome FROM motorista mo WHERE mo.motorista_id = multa.motorista_id)$q$, 'Teste Válido B');
SELECT testes.rodar('Gatilhos','Multa fora de qualquer viagem fica sem condutor (alerta)',
 $q$INSERT INTO multa (auto_infracao,veiculo_id,data_hora_infracao,enquadramento,descricao,gravidade,data_notificacao)
    VALUES ('TST0006',testes.v('TST1A00'),'2026-11-10 23:00-03','CTB art. 218, I','teste','media','2026-11-13')
    RETURNING COALESCE(motorista_id::text,'NULL') || ' / auto=' || condutor_auto$q$, 'NULL / auto=false');

-- ------------------------------------------------------------- RELATÓRIO
\pset footer off
SELECT id, descricao, obtido,
       CASE WHEN passou THEN 'PASSOU' ELSE 'FALHOU' END AS status
  FROM testes.resultado ORDER BY id;
SELECT categoria, count(*) AS testes, count(*) FILTER (WHERE passou) AS passaram
  FROM testes.resultado GROUP BY categoria
 UNION ALL SELECT 'TOTAL', count(*), count(*) FILTER (WHERE passou) FROM testes.resultado;
\copy (SELECT id,categoria,descricao,esperado,obtido,restricao,mensagem,passou FROM testes.resultado ORDER BY id) TO 'evidencias/resultado_testes.csv' CSV HEADER
ROLLBACK;
