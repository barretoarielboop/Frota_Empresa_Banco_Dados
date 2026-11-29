-- =====================================================================
-- 02_gatilhos.sql — regras de negócio que dependem de outras tabelas.
-- Todas recusam a operação com SIGNAL SQLSTATE '45000' (erro MySQL 1644)
-- e uma mensagem em português, exibida pelo sistema ao usuário.
--
-- Concorrência: os procedimentos travam a linha do caminhão e a do
-- motorista com SELECT ... FOR UPDATE (sempre nessa ordem, para evitar
-- impasse). Duas gravações para o mesmo caminhão entram em fila; a
-- segunda só confere a agenda depois que a primeira terminou, e as
-- leituras de conferência são "locking reads" (FOR SHARE), que enxergam
-- o dado mais recente confirmado.
-- =====================================================================

DELIMITER $$

-- ---------------------------------------------------------------------
-- CPF: valida os dois dígitos verificadores (módulo 11)
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_cpf_valido(c CHAR(11)) RETURNS BOOLEAN
DETERMINISTIC NO SQL
BEGIN
  DECLARE s INT DEFAULT 0; DECLARE i INT DEFAULT 1; DECLARE d1 INT; DECLARE d2 INT;
  IF c IS NULL OR NOT REGEXP_LIKE(c, '^[0-9]{11}$') OR CHAR_LENGTH(REPLACE(c, LEFT(c,1), '')) = 0 THEN RETURN FALSE; END IF;  -- 11 dígitos iguais
  WHILE i <= 9 DO SET s = s + CAST(SUBSTRING(c,i,1) AS UNSIGNED) * (11 - i); SET i = i + 1; END WHILE;
  SET d1 = (s * 10) % 11; IF d1 = 10 THEN SET d1 = 0; END IF;
  SET s = 0; SET i = 1;
  WHILE i <= 10 DO SET s = s + CAST(SUBSTRING(c,i,1) AS UNSIGNED) * (12 - i); SET i = i + 1; END WHILE;
  SET d2 = (s * 10) % 11; IF d2 = 10 THEN SET d2 = 0; END IF;
  RETURN d1 = CAST(SUBSTRING(c,10,1) AS UNSIGNED) AND d2 = CAST(SUBSTRING(c,11,1) AS UNSIGNED);
END$$

CREATE TRIGGER trg_motorista_bi BEFORE INSERT ON motorista FOR EACH ROW
BEGIN
  IF NOT fn_cpf_valido(NEW.cpf) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'CPF inválido: dígitos verificadores não conferem';
  END IF;
END$$

CREATE TRIGGER trg_motorista_bu BEFORE UPDATE ON motorista FOR EACH ROW
BEGIN
  IF NOT fn_cpf_valido(NEW.cpf) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'CPF inválido: dígitos verificadores não conferem';
  END IF;
END$$

-- ---------------------------------------------------------------------
-- VIAGEM
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_valida_viagem(
  IN p_id BIGINT UNSIGNED, IN p_cam INT UNSIGNED, IN p_mot INT UNSIGNED,
  IN p_saida DATETIME, IN p_chegada DATETIME, IN p_km INT UNSIGNED, IN p_km_chegada INT UNSIGNED,
  IN p_carga INT UNSIGNED, IN p_insert BOOLEAN)
proc: BEGIN
  DECLARE v_placa CHAR(7); DECLARE v_status VARCHAR(20); DECLARE v_cat INT; DECLARE v_cat_txt CHAR(1);
  DECLARE v_carga INT UNSIGNED;
  DECLARE m_nome VARCHAR(100); DECLARE m_cat INT; DECLARE m_cat_txt CHAR(1); DECLARE m_val DATE; DECLARE m_ativo BOOLEAN;
  DECLARE f DATETIME DEFAULT NULL; DECLARE km_ant INT UNSIGNED DEFAULT NULL; DECLARE km_prox INT UNSIGNED DEFAULT NULL;
  DECLARE msg VARCHAR(255);
  DECLARE v_fim DATETIME DEFAULT COALESCE(p_chegada, '9999-12-31 23:59:59');

  -- trava a linha do caminhão e depois a do motorista (ordem fixa)
  SELECT placa, status, categoria_cnh_exigida + 0, categoria_cnh_exigida, carga_max_kg
    INTO v_placa, v_status, v_cat, v_cat_txt, v_carga
    FROM caminhao WHERE caminhao_id = p_cam FOR UPDATE;
  SELECT nome, cnh_categoria + 0, cnh_categoria, cnh_validade, ativo
    INTO m_nome, m_cat, m_cat_txt, m_val, m_ativo
    FROM motorista WHERE motorista_id = p_mot FOR UPDATE;
  IF v_placa IS NULL OR m_nome IS NULL THEN LEAVE proc; END IF;   -- FK / NOT NULL reportam o erro

  IF NOT m_ativo THEN
    SET msg = CONCAT('Motorista ', m_nome, ' está inativo');
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = msg;
  END IF;
  IF m_val < CAST(p_saida AS DATE) THEN
    SET msg = CONCAT('CNH de ', m_nome, ' vencida em ', DATE_FORMAT(m_val, '%d/%m/%Y'));
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = msg;
  END IF;
  IF m_cat < v_cat THEN
    SET msg = CONCAT('CNH categoria ', m_cat_txt, ' de ', m_nome, ' não habilita o caminhão ', v_placa,
                     ' (exige categoria ', v_cat_txt, ')');
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = msg;
  END IF;
  IF p_insert AND v_status <> 'ativo' THEN
    SET msg = CONCAT('Caminhão ', v_placa, ' indisponível (situação: ', v_status, ')');
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = msg;
  END IF;
  IF p_carga > v_carga THEN
    SET msg = CONCAT('Carga de ', p_carga, ' kg excede a capacidade de ', v_carga, ' kg do caminhão ', v_placa);
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = msg;
  END IF;

  -- As viagens já gravadas nunca se sobrepõem; logo, ordenadas pela saída, também
  -- estão ordenadas pelo fim. Basta conferir a ÚLTIMA viagem que começou antes do
  -- fim da nova: se ela não invade o período, nenhuma outra invade. Uma única
  -- busca no índice (caminhao_id, saida, fim), em vez de varrer a agenda inteira.
  SELECT fim INTO f FROM viagem
   WHERE caminhao_id = p_cam AND saida < v_fim AND viagem_id <> COALESCE(p_id, 0)
   ORDER BY saida DESC LIMIT 1
   FOR SHARE;
  IF f > p_saida THEN
    SET msg = CONCAT('Caminhão ', v_placa, ' já está em viagem nesse período');
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = msg;
  END IF;

  SET f = NULL;
  SELECT fim INTO f FROM viagem
   WHERE motorista_id = p_mot AND saida < v_fim AND viagem_id <> COALESCE(p_id, 0)
   ORDER BY saida DESC LIMIT 1
   FOR SHARE;
  IF f > p_saida THEN
    SET msg = CONCAT('O motorista ', m_nome, ' já está em outra viagem nesse período');
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = msg;
  END IF;

  SELECT km_chegada INTO km_ant FROM viagem
   WHERE caminhao_id = p_cam AND saida < p_saida AND viagem_id <> COALESCE(p_id, 0)
   ORDER BY saida DESC LIMIT 1
   FOR SHARE;
  IF km_ant IS NOT NULL AND p_km < km_ant THEN
    SET msg = CONCAT('Odômetro regressivo no caminhão ', v_placa, ': saída com ', p_km,
                     ' km, mas a viagem anterior terminou com ', km_ant, ' km');
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = msg;
  END IF;

  -- lançamento retroativo: também não pode ultrapassar o km da viagem SEGUINTE
  SELECT km_saida INTO km_prox FROM viagem
   WHERE caminhao_id = p_cam AND saida > p_saida AND viagem_id <> COALESCE(p_id, 0)
   ORDER BY saida ASC LIMIT 1
   FOR SHARE;
  IF km_prox IS NOT NULL AND COALESCE(p_km_chegada, p_km) > km_prox THEN
    SET msg = CONCAT('Odômetro incoerente no caminhão ', v_placa, ': esta viagem termina com ',
                     COALESCE(p_km_chegada, p_km), ' km, mas a viagem seguinte já sai com ', km_prox, ' km');
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = msg;
  END IF;
END$$

CREATE TRIGGER trg_viagem_bi BEFORE INSERT ON viagem FOR EACH ROW
BEGIN
  CALL sp_valida_viagem(NULL, NEW.caminhao_id, NEW.motorista_id, NEW.saida, NEW.chegada,
                        NEW.km_saida, NEW.km_chegada, NEW.carga_kg, TRUE);
END$$

CREATE TRIGGER trg_viagem_bu BEFORE UPDATE ON viagem FOR EACH ROW
BEGIN
  CALL sp_valida_viagem(OLD.viagem_id, NEW.caminhao_id, NEW.motorista_id, NEW.saida, NEW.chegada,
                        NEW.km_saida, NEW.km_chegada, NEW.carga_kg, FALSE);
END$$

-- ---------------------------------------------------------------------
-- ABASTECIMENTO: volume ≤ tanque (ARLA 32 ≤ 100 L) e odômetro crescente
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_valida_abastecimento(
  IN p_id BIGINT UNSIGNED, IN p_cam INT UNSIGNED, IN p_comb VARCHAR(20),
  IN p_litros DECIMAL(7,2), IN p_dh DATETIME, IN p_km INT UNSIGNED)
proc: BEGIN
  DECLARE v_placa CHAR(7); DECLARE v_tanque DECIMAL(6,1);
  DECLARE km_ant INT UNSIGNED DEFAULT NULL; DECLARE km_prox INT UNSIGNED DEFAULT NULL; DECLARE msg VARCHAR(255);

  SELECT placa, capacidade_tanque_l INTO v_placa, v_tanque
    FROM caminhao WHERE caminhao_id = p_cam FOR UPDATE;
  IF v_placa IS NULL THEN LEAVE proc; END IF;

  IF p_comb <> 'arla32' AND p_litros > v_tanque THEN
    SET msg = CONCAT('Abastecimento de ', p_litros, ' L excede o tanque de ', v_tanque, ' L do caminhão ', v_placa);
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = msg;
  END IF;
  IF p_comb = 'arla32' AND p_litros > 100 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'ARLA 32: máximo de 100 L por abastecimento';
  END IF;

  SELECT km_odometro INTO km_ant FROM abastecimento
   WHERE caminhao_id = p_cam AND data_hora < p_dh AND abastecimento_id <> COALESCE(p_id, 0)
   ORDER BY data_hora DESC LIMIT 1
   FOR SHARE;
  IF km_ant IS NOT NULL AND p_km < km_ant THEN
    SET msg = CONCAT('Odômetro regressivo no abastecimento do caminhão ', v_placa, ': ', p_km, ' km < ', km_ant, ' km');
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = msg;
  END IF;

  -- lançamento retroativo: não pode passar do odômetro do abastecimento SEGUINTE
  SELECT km_odometro INTO km_prox FROM abastecimento
   WHERE caminhao_id = p_cam AND data_hora > p_dh AND abastecimento_id <> COALESCE(p_id, 0)
   ORDER BY data_hora ASC LIMIT 1
   FOR SHARE;
  IF km_prox IS NOT NULL AND p_km > km_prox THEN
    SET msg = CONCAT('Odômetro incoerente no abastecimento do caminhão ', v_placa, ': ', p_km,
                     ' km, mas o abastecimento seguinte registra ', km_prox, ' km');
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = msg;
  END IF;
END$$

CREATE TRIGGER trg_abast_bi BEFORE INSERT ON abastecimento FOR EACH ROW
BEGIN
  CALL sp_valida_abastecimento(NULL, NEW.caminhao_id, NEW.combustivel, NEW.litros, NEW.data_hora, NEW.km_odometro);
END$$

CREATE TRIGGER trg_abast_bu BEFORE UPDATE ON abastecimento FOR EACH ROW
BEGIN
  CALL sp_valida_abastecimento(OLD.abastecimento_id, NEW.caminhao_id, NEW.combustivel, NEW.litros,
                               NEW.data_hora, NEW.km_odometro);
END$$

-- ---------------------------------------------------------------------
-- MULTA: identificação automática do condutor pela viagem que contém o
-- instante da infração. A regra de não sobreposição garante no máximo uma.
-- ---------------------------------------------------------------------
CREATE TRIGGER trg_multa_bi BEFORE INSERT ON multa FOR EACH ROW
BEGIN
  IF NEW.motorista_id IS NULL THEN
    -- a última viagem que saiu até o instante da infração; vale se ainda não tinha chegado
    SET NEW.motorista_id = (SELECT u.motorista_id FROM
                             (SELECT v.motorista_id, v.fim FROM viagem v
                               WHERE v.caminhao_id = NEW.caminhao_id AND v.saida <= NEW.data_hora_infracao
                               ORDER BY v.saida DESC LIMIT 1) u
                            WHERE u.fim > NEW.data_hora_infracao);
    SET NEW.condutor_auto = (NEW.motorista_id IS NOT NULL);
  END IF;
END$$

-- ---------------------------------------------------------------------
-- MANUTENCAO: sem períodos sobrepostos; caminhão na oficina fica
-- "em_manutencao" (e volta a "ativo" quando a saída é registrada)
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_valida_manutencao(IN p_id INT UNSIGNED, IN p_cam INT UNSIGNED, IN p_ent DATE, IN p_sai DATE)
proc: BEGIN
  DECLARE v_placa CHAR(7); DECLARE n INT DEFAULT 0; DECLARE msg VARCHAR(255);
  SELECT placa INTO v_placa FROM caminhao WHERE caminhao_id = p_cam FOR UPDATE;
  IF v_placa IS NULL THEN LEAVE proc; END IF;
  SELECT COUNT(*) INTO n FROM manutencao
   WHERE caminhao_id = p_cam AND manutencao_id <> COALESCE(p_id, 0)
     AND data_entrada <= COALESCE(p_sai, '9999-12-31')
     AND COALESCE(data_saida, '9999-12-31') >= p_ent
   FOR SHARE;
  IF n > 0 THEN
    SET msg = CONCAT('Caminhão ', v_placa, ' já tem manutenção registrada nesse período');
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = msg;
  END IF;
END$$

CREATE PROCEDURE sp_atualiza_status_caminhao(IN p_cam INT UNSIGNED)
BEGIN
  UPDATE caminhao
     SET status = IF(EXISTS (SELECT 1 FROM manutencao WHERE caminhao_id = p_cam AND data_saida IS NULL),
                     'em_manutencao', 'ativo')
   WHERE caminhao_id = p_cam AND status <> 'baixado';
END$$

CREATE TRIGGER trg_manut_bi BEFORE INSERT ON manutencao FOR EACH ROW
BEGIN
  CALL sp_valida_manutencao(NULL, NEW.caminhao_id, NEW.data_entrada, NEW.data_saida);
END$$

CREATE TRIGGER trg_manut_bu BEFORE UPDATE ON manutencao FOR EACH ROW
BEGIN
  CALL sp_valida_manutencao(OLD.manutencao_id, NEW.caminhao_id, NEW.data_entrada, NEW.data_saida);
END$$

CREATE TRIGGER trg_manut_ai AFTER INSERT ON manutencao FOR EACH ROW
BEGIN
  CALL sp_atualiza_status_caminhao(NEW.caminhao_id);
END$$

CREATE TRIGGER trg_manut_au AFTER UPDATE ON manutencao FOR EACH ROW
BEGIN
  CALL sp_atualiza_status_caminhao(NEW.caminhao_id);
END$$

-- ---------------------------------------------------------------------
-- EDIÇÃO E EXCLUSÃO
-- ---------------------------------------------------------------------
-- Viagem que sustenta uma multa não pode sumir: a multa ficaria com um
-- condutor sem viagem que comprove quem dirigia.
CREATE TRIGGER trg_viagem_bd BEFORE DELETE ON viagem FOR EACH ROW
BEGIN
  IF EXISTS (SELECT 1 FROM multa
              WHERE caminhao_id = OLD.caminhao_id AND motorista_id = OLD.motorista_id
                AND data_hora_infracao >= OLD.saida AND data_hora_infracao < OLD.fim) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT =
      'Não é possível excluir: há multa atribuída ao motorista por esta viagem';
  END IF;
END$$

-- A situação "em_manutencao" é controlada pelos registros de manutenção.
CREATE TRIGGER trg_caminhao_bu BEFORE UPDATE ON caminhao FOR EACH ROW
BEGIN
  DECLARE aberta BOOLEAN DEFAULT FALSE;
  SET aberta = EXISTS (SELECT 1 FROM manutencao WHERE caminhao_id = NEW.caminhao_id AND data_saida IS NULL);
  IF NEW.status = 'ativo' AND aberta THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT =
      'O caminhão está na oficina: registre a saída da manutenção para reativá-lo';
  END IF;
  IF NEW.status = 'em_manutencao' AND NOT aberta THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT =
      'A situação "em manutenção" é definida ao registrar uma manutenção aberta';
  END IF;
END$$

-- Multa editada: sem condutor (ou com caminhão/horário alterados e condutor
-- automático) → o banco identifica de novo; condutor trocado à mão → deixa de
-- ser automático.
CREATE TRIGGER trg_multa_bu BEFORE UPDATE ON multa FOR EACH ROW
BEGIN
  IF NEW.motorista_id IS NULL
     OR (OLD.condutor_auto AND NEW.motorista_id <=> OLD.motorista_id
         AND (NEW.caminhao_id <> OLD.caminhao_id OR NEW.data_hora_infracao <> OLD.data_hora_infracao)) THEN
    SET NEW.motorista_id = (SELECT u.motorista_id FROM
                             (SELECT v.motorista_id, v.fim FROM viagem v
                               WHERE v.caminhao_id = NEW.caminhao_id AND v.saida <= NEW.data_hora_infracao
                               ORDER BY v.saida DESC LIMIT 1) u
                            WHERE u.fim > NEW.data_hora_infracao);
    SET NEW.condutor_auto = (NEW.motorista_id IS NOT NULL);
  ELSEIF NOT (NEW.motorista_id <=> OLD.motorista_id) THEN
    SET NEW.condutor_auto = FALSE;
  END IF;
END$$

-- Manutenção apagada: recalcula a situação do caminhão.
CREATE TRIGGER trg_manut_ad AFTER DELETE ON manutencao FOR EACH ROW
BEGIN
  CALL sp_atualiza_status_caminhao(OLD.caminhao_id);
END$$

DELIMITER ;
