-- =====================================================================
-- Sistema de Gestão de Frota de Caminhões — Tema 28
-- 01_schema.sql — tabelas, tipos e restrições declarativas (MySQL 8.0)
-- Executar dentro do banco desejado (ex.: USE frota;)
-- =====================================================================

-- ---------------------------------------------------------------------
-- CAMINHAO
-- ---------------------------------------------------------------------
CREATE TABLE caminhao (
  caminhao_id           INT UNSIGNED  NOT NULL AUTO_INCREMENT,
  placa                 CHAR(7)       NOT NULL,
  renavam               CHAR(11)      NOT NULL,
  marca                 VARCHAR(30)   NOT NULL,
  modelo                VARCHAR(40)   NOT NULL,
  ano                   SMALLINT      NOT NULL,
  tipo                  ENUM('toco','truck','bitruck','cavalo_mecanico') NOT NULL,
  capacidade_tanque_l   DECIMAL(6,1)  NOT NULL,
  carga_max_kg          INT UNSIGNED  NOT NULL,
  categoria_cnh_exigida ENUM('C','D','E') NOT NULL,
  intervalo_revisao_km  INT UNSIGNED  NOT NULL DEFAULT 20000,
  status                ENUM('ativo','em_manutencao','baixado') NOT NULL DEFAULT 'ativo',
  data_aquisicao        DATE          NOT NULL,
  PRIMARY KEY (caminhao_id),
  CONSTRAINT uq_caminhao_placa   UNIQUE (placa),
  CONSTRAINT uq_caminhao_renavam UNIQUE (renavam),
  -- placa antiga (ABC1234) ou Mercosul (ABC1D23), só maiúsculas ('c' = sensível a caixa)
  CONSTRAINT ck_caminhao_placa   CHECK (REGEXP_LIKE(placa, '^[A-Z]{3}[0-9][A-Z0-9][0-9]{2}$', 'c')),
  CONSTRAINT ck_caminhao_renavam CHECK (REGEXP_LIKE(renavam, '^[0-9]{11}$')),
  CONSTRAINT ck_caminhao_ano     CHECK (ano BETWEEN 1990 AND 2100),
  CONSTRAINT ck_caminhao_tanque  CHECK (capacidade_tanque_l > 0 AND capacidade_tanque_l <= 1500),
  CONSTRAINT ck_caminhao_carga   CHECK (carga_max_kg BETWEEN 1000 AND 74000),
  CONSTRAINT ck_caminhao_revisao CHECK (intervalo_revisao_km BETWEEN 1000 AND 100000)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- MOTORISTA  (dígitos do CPF validados por gatilho: CHECK do MySQL
--             não pode chamar funções armazenadas)
-- ---------------------------------------------------------------------
CREATE TABLE motorista (
  motorista_id   INT UNSIGNED  NOT NULL AUTO_INCREMENT,
  nome           VARCHAR(100)  NOT NULL,
  cpf            CHAR(11)      NOT NULL,
  cnh_numero     CHAR(11)      NOT NULL,
  -- ordem do ENUM = ordem de habilitação: C < D < E
  cnh_categoria  ENUM('C','D','E') NOT NULL,
  cnh_validade   DATE          NOT NULL,
  data_admissao  DATE          NOT NULL,
  ativo          BOOLEAN       NOT NULL DEFAULT TRUE,
  PRIMARY KEY (motorista_id),
  CONSTRAINT uq_motorista_cpf UNIQUE (cpf),
  CONSTRAINT uq_motorista_cnh UNIQUE (cnh_numero),
  CONSTRAINT ck_motorista_cpf CHECK (REGEXP_LIKE(cpf, '^[0-9]{11}$')),
  CONSTRAINT ck_motorista_cnh CHECK (REGEXP_LIKE(cnh_numero, '^[0-9]{11}$'))
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- VIAGEM  (intervalo de uso [saida, chegada); chegada NULL = em andamento)
-- ---------------------------------------------------------------------
CREATE TABLE viagem (
  viagem_id       BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  caminhao_id     INT UNSIGNED  NOT NULL,
  motorista_id    INT UNSIGNED  NOT NULL,
  saida           DATETIME      NOT NULL,
  chegada         DATETIME      NULL,
  km_saida        INT UNSIGNED  NOT NULL,
  km_chegada      INT UNSIGNED  NULL,
  origem          VARCHAR(60)   NOT NULL,
  destino         VARCHAR(60)   NOT NULL,
  carga_kg        INT UNSIGNED  NOT NULL DEFAULT 0,
  descricao_carga VARCHAR(80)   NULL,
  -- fim efetivo para buscas de sobreposição (em andamento = futuro distante)
  fim             DATETIME AS (COALESCE(chegada, '9999-12-31 23:59:59')) STORED,
  PRIMARY KEY (viagem_id),
  CONSTRAINT fk_viagem_caminhao  FOREIGN KEY (caminhao_id)  REFERENCES caminhao (caminhao_id)   ON DELETE RESTRICT,
  CONSTRAINT fk_viagem_motorista FOREIGN KEY (motorista_id) REFERENCES motorista (motorista_id) ON DELETE RESTRICT,
  CONSTRAINT ck_viagem_tempo      CHECK (chegada IS NULL OR chegada > saida),
  CONSTRAINT ck_viagem_km         CHECK (km_chegada IS NULL OR km_chegada >= km_saida),
  CONSTRAINT ck_viagem_fechamento CHECK ((chegada IS NULL) = (km_chegada IS NULL))
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- ABASTECIMENTO
-- ---------------------------------------------------------------------
CREATE TABLE abastecimento (
  abastecimento_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  caminhao_id   INT UNSIGNED   NOT NULL,
  motorista_id  INT UNSIGNED   NOT NULL,
  data_hora     DATETIME       NOT NULL,
  combustivel   ENUM('diesel_s10','diesel_s500','arla32') NOT NULL,
  litros        DECIMAL(7,2)   NOT NULL,
  preco_litro   DECIMAL(6,3)   NOT NULL,
  valor_total   DECIMAL(10,2)  AS (ROUND(litros * preco_litro, 2)) STORED,
  km_odometro   INT UNSIGNED   NOT NULL,
  posto         VARCHAR(60)    NOT NULL,
  PRIMARY KEY (abastecimento_id),
  CONSTRAINT fk_abast_caminhao  FOREIGN KEY (caminhao_id)  REFERENCES caminhao (caminhao_id)   ON DELETE RESTRICT,
  CONSTRAINT fk_abast_motorista FOREIGN KEY (motorista_id) REFERENCES motorista (motorista_id) ON DELETE RESTRICT,
  CONSTRAINT ck_abast_litros CHECK (litros > 0),
  CONSTRAINT ck_abast_preco  CHECK (preco_litro > 0 AND preco_litro < 20)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- MULTA  (valor e pontos: CTB arts. 258 e 259; prazo de indicação:
--         30 dias da notificação, CTB art. 257 §7º)
-- ---------------------------------------------------------------------
CREATE TABLE multa (
  multa_id           INT UNSIGNED  NOT NULL AUTO_INCREMENT,
  auto_infracao      VARCHAR(20)   NOT NULL,
  caminhao_id        INT UNSIGNED  NOT NULL,
  motorista_id       INT UNSIGNED  NULL,        -- NULL = condutor não identificado
  condutor_auto      BOOLEAN       NOT NULL DEFAULT FALSE,
  data_hora_infracao DATETIME      NOT NULL,
  enquadramento      VARCHAR(30)   NOT NULL,
  descricao          VARCHAR(120)  NOT NULL,
  gravidade          ENUM('leve','media','grave','gravissima') NOT NULL,
  fator              TINYINT UNSIGNED NOT NULL DEFAULT 1,
  valor              DECIMAL(8,2) AS (fator * CASE gravidade WHEN 'leve' THEN 88.38 WHEN 'media' THEN 130.16
                                                             WHEN 'grave' THEN 195.23 ELSE 293.47 END) STORED,
  pontos             TINYINT AS (CASE gravidade WHEN 'leve' THEN 3 WHEN 'media' THEN 4
                                                WHEN 'grave' THEN 5 ELSE 7 END) STORED,
  data_notificacao   DATE          NOT NULL,
  prazo_indicacao    DATE AS (data_notificacao + INTERVAL 30 DAY) STORED,
  situacao           ENUM('aberta','indicada','paga','recorrida') NOT NULL DEFAULT 'aberta',
  PRIMARY KEY (multa_id),
  CONSTRAINT uq_multa_auto      UNIQUE (auto_infracao),
  CONSTRAINT fk_multa_caminhao  FOREIGN KEY (caminhao_id)  REFERENCES caminhao (caminhao_id)   ON DELETE RESTRICT,
  CONSTRAINT fk_multa_motorista FOREIGN KEY (motorista_id) REFERENCES motorista (motorista_id) ON DELETE RESTRICT,
  CONSTRAINT ck_multa_fator     CHECK (fator IN (1,2,3,5,10,20,60) AND (fator = 1 OR gravidade = 'gravissima')),
  CONSTRAINT ck_multa_notif     CHECK (data_notificacao >= CAST(data_hora_infracao AS DATE)),
  CONSTRAINT ck_multa_indicada  CHECK (situacao <> 'indicada' OR motorista_id IS NOT NULL)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- MANUTENCAO
-- ---------------------------------------------------------------------
CREATE TABLE manutencao (
  manutencao_id INT UNSIGNED   NOT NULL AUTO_INCREMENT,
  caminhao_id   INT UNSIGNED   NOT NULL,
  tipo          ENUM('preventiva','corretiva') NOT NULL,
  data_entrada  DATE           NOT NULL,
  data_saida    DATE           NULL,             -- NULL = ainda na oficina
  km_caminhao   INT UNSIGNED   NOT NULL,
  descricao     VARCHAR(200)   NOT NULL,
  oficina       VARCHAR(60)    NOT NULL,
  custo         DECIMAL(10,2)  NOT NULL DEFAULT 0,
  PRIMARY KEY (manutencao_id),
  CONSTRAINT fk_manut_caminhao FOREIGN KEY (caminhao_id) REFERENCES caminhao (caminhao_id) ON DELETE RESTRICT,
  CONSTRAINT ck_manut_datas CHECK (data_saida IS NULL OR data_saida >= data_entrada),
  CONSTRAINT ck_manut_custo CHECK (custo >= 0)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- ROBO_EXECUCAO — histórico do robô de testes (o robô testa outro banco,
-- frota_teste; aqui fica só o relatório de cada execução)
-- ---------------------------------------------------------------------
CREATE TABLE robo_execucao (
  execucao_id  INT UNSIGNED  NOT NULL AUTO_INCREMENT,
  iniciado_em  DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
  intensidade  ENUM('leve','medio','pesado') NOT NULL,
  nota         TINYINT UNSIGNED NOT NULL,
  duracao_s    DECIMAL(8,2)  NOT NULL,
  relatorio    JSON          NOT NULL,
  PRIMARY KEY (execucao_id),
  CONSTRAINT ck_robo_nota CHECK (nota <= 100)
) ENGINE=InnoDB;
