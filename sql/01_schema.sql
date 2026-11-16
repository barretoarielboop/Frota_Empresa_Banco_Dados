-- =====================================================================
-- Projeto de Banco de Dados — Tema 28: Frota de Empresa
-- 01_schema.sql — tipos, domínios, tabelas e restrições declarativas
-- SGBD: PostgreSQL 16
-- =====================================================================
DROP SCHEMA IF EXISTS frota CASCADE;
CREATE SCHEMA frota;
SET search_path TO frota, public;

-- btree_gist permite combinar "=" (inteiro) e "&&" (intervalo) num mesmo
-- índice GiST, requisito das restrições EXCLUDE usadas em VIAGEM e MANUTENCAO.
CREATE EXTENSION IF NOT EXISTS btree_gist;

-- ---------------------------------------------------------------------
-- 1. Funções auxiliares usadas por domínios
-- ---------------------------------------------------------------------
-- Validação de CPF pelos dois dígitos verificadores (módulo 11).
CREATE FUNCTION cpf_valido(c text) RETURNS boolean
LANGUAGE plpgsql IMMUTABLE STRICT AS $$
DECLARE s int; d1 int; d2 int; i int;
BEGIN
  IF c !~ '^[0-9]{11}$' OR c ~ '^(.)\1{10}$' THEN RETURN false; END IF;
  s := 0; FOR i IN 1..9  LOOP s := s + substr(c,i,1)::int * (11-i); END LOOP;
  d1 := (s*10) % 11; IF d1 = 10 THEN d1 := 0; END IF;
  s := 0; FOR i IN 1..10 LOOP s := s + substr(c,i,1)::int * (12-i); END LOOP;
  d2 := (s*10) % 11; IF d2 = 10 THEN d2 := 0; END IF;
  RETURN d1 = substr(c,10,1)::int AND d2 = substr(c,11,1)::int;
END $$;

-- ---------------------------------------------------------------------
-- 2. Domínios e tipos enumerados
-- ---------------------------------------------------------------------
-- Placa: aceita o padrão antigo (ABC1234) e o Mercosul (ABC1D23).
CREATE DOMAIN placa_t AS char(7)
  CHECK (VALUE ~ '^[A-Z]{3}[0-9][A-Z0-9][0-9]{2}$');

CREATE DOMAIN cpf_t AS char(11)
  CHECK (cpf_valido(VALUE));

-- A ordem de declaração do ENUM define a ordem de comparação:
-- B < C < D < E. Assim "cnh_categoria >= categoria_exigida" expressa a
-- regra de habilitação (quem tem D também dirige C e B).
CREATE TYPE categoria_cnh    AS ENUM ('B','C','D','E');
CREATE TYPE motorizacao_t    AS ENUM ('flex','gasolina','etanol','diesel');
CREATE TYPE combustivel_t    AS ENUM ('gasolina','etanol','diesel');
CREATE TYPE situacao_veiculo AS ENUM ('ativo','em_manutencao','baixado');
CREATE TYPE gravidade_t      AS ENUM ('leve','media','grave','gravissima');
CREATE TYPE situacao_multa   AS ENUM ('aberta','indicada','paga','recorrida');
CREATE TYPE tipo_manutencao  AS ENUM ('preventiva','corretiva');

-- ---------------------------------------------------------------------
-- 3. Tabelas
-- ---------------------------------------------------------------------
CREATE TABLE veiculo (
  veiculo_id           integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  placa                placa_t      NOT NULL,
  renavam              char(11)     NOT NULL,
  marca                varchar(30)  NOT NULL,
  modelo               varchar(40)  NOT NULL,
  ano_fabricacao       smallint     NOT NULL,
  combustivel          motorizacao_t NOT NULL,
  capacidade_tanque    numeric(5,1) NOT NULL,
  categoria_exigida    categoria_cnh NOT NULL,
  intervalo_revisao_km integer      NOT NULL DEFAULT 10000,
  situacao             situacao_veiculo NOT NULL DEFAULT 'ativo',
  data_aquisicao       date         NOT NULL,
  CONSTRAINT uq_veiculo_placa   UNIQUE (placa),
  CONSTRAINT uq_veiculo_renavam UNIQUE (renavam),
  CONSTRAINT ck_veiculo_renavam CHECK (renavam ~ '^[0-9]{11}$'),
  CONSTRAINT ck_veiculo_ano     CHECK (ano_fabricacao BETWEEN 1990 AND 2100),
  CONSTRAINT ck_veiculo_tanque  CHECK (capacidade_tanque > 0 AND capacidade_tanque <= 1500),
  CONSTRAINT ck_veiculo_revisao CHECK (intervalo_revisao_km BETWEEN 1000 AND 100000)
);

CREATE TABLE motorista (
  motorista_id   integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  nome           varchar(100)  NOT NULL,
  cpf            cpf_t         NOT NULL,
  cnh_numero     char(11)      NOT NULL,
  cnh_categoria  categoria_cnh NOT NULL,
  cnh_validade   date          NOT NULL,
  data_admissao  date          NOT NULL,
  ativo          boolean       NOT NULL DEFAULT true,
  CONSTRAINT uq_motorista_cpf UNIQUE (cpf),
  CONSTRAINT uq_motorista_cnh UNIQUE (cnh_numero),
  CONSTRAINT ck_motorista_cnh CHECK (cnh_numero ~ '^[0-9]{11}$')
);

CREATE TABLE viagem (
  viagem_id     bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  veiculo_id    integer     NOT NULL REFERENCES veiculo   ON DELETE RESTRICT,
  motorista_id  integer     NOT NULL REFERENCES motorista ON DELETE RESTRICT,
  saida         timestamptz NOT NULL,
  chegada       timestamptz,            -- NULL = viagem em andamento
  km_saida      integer     NOT NULL,
  km_chegada    integer,
  origem        varchar(60) NOT NULL,
  destino       varchar(60) NOT NULL,
  -- Período de uso do veículo, [saida, chegada). Chegada NULL vira limite
  -- superior aberto (viagem em andamento bloqueia o veículo e o motorista).
  periodo       tstzrange GENERATED ALWAYS AS (
                  CASE WHEN chegada IS NULL OR chegada > saida
                       THEN tstzrange(saida, chegada, '[)') END) STORED,
  CONSTRAINT ck_viagem_tempo      CHECK (chegada IS NULL OR chegada > saida),
  CONSTRAINT ck_viagem_km_pos     CHECK (km_saida >= 0),
  CONSTRAINT ck_viagem_km         CHECK (km_chegada IS NULL OR km_chegada >= km_saida),
  CONSTRAINT ck_viagem_fechamento CHECK ((chegada IS NULL) = (km_chegada IS NULL)),
  -- Um veículo não pode estar em duas viagens ao mesmo tempo...
  CONSTRAINT ex_viagem_veiculo   EXCLUDE USING gist (veiculo_id   WITH =, periodo WITH &&),
  -- ...nem um motorista dirigir dois veículos ao mesmo tempo.
  CONSTRAINT ex_viagem_motorista EXCLUDE USING gist (motorista_id WITH =, periodo WITH &&)
);

CREATE TABLE abastecimento (
  abastecimento_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  veiculo_id    integer       NOT NULL REFERENCES veiculo   ON DELETE RESTRICT,
  motorista_id  integer       NOT NULL REFERENCES motorista ON DELETE RESTRICT,
  data_hora     timestamptz   NOT NULL,
  combustivel   combustivel_t NOT NULL,
  litros        numeric(7,2)  NOT NULL,
  preco_litro   numeric(6,3)  NOT NULL,
  valor_total   numeric(10,2) GENERATED ALWAYS AS (round(litros * preco_litro, 2)) STORED,
  km_odometro   integer       NOT NULL,
  posto         varchar(60)   NOT NULL,
  CONSTRAINT ck_abast_litros CHECK (litros > 0),
  CONSTRAINT ck_abast_preco  CHECK (preco_litro > 0 AND preco_litro < 20),
  CONSTRAINT ck_abast_km     CHECK (km_odometro >= 0)
);

CREATE TABLE multa (
  multa_id           integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  auto_infracao      varchar(20)  NOT NULL,
  veiculo_id         integer      NOT NULL REFERENCES veiculo   ON DELETE RESTRICT,
  motorista_id       integer      REFERENCES motorista ON DELETE RESTRICT, -- NULL = não identificado
  condutor_auto      boolean      NOT NULL DEFAULT false, -- identificado pelo gatilho?
  data_hora_infracao timestamptz  NOT NULL,
  enquadramento      varchar(30)  NOT NULL,   -- artigo do CTB
  descricao          varchar(120) NOT NULL,
  gravidade          gravidade_t  NOT NULL,
  fator              smallint     NOT NULL DEFAULT 1,
  -- Valor e pontos derivados da gravidade (CTB arts. 258 e 259):
  valor              numeric(8,2) GENERATED ALWAYS AS (
                       fator * CASE gravidade WHEN 'leve'  THEN 88.38
                                              WHEN 'media' THEN 130.16
                                              WHEN 'grave' THEN 195.23
                                              ELSE 293.47 END) STORED,
  pontos             smallint GENERATED ALWAYS AS (
                       CASE gravidade WHEN 'leve' THEN 3 WHEN 'media' THEN 4
                                      WHEN 'grave' THEN 5 ELSE 7 END) STORED,
  data_notificacao   date         NOT NULL,
  -- Prazo legal de 30 dias para indicar o condutor (CTB art. 257, §7º)
  prazo_indicacao    date GENERATED ALWAYS AS (data_notificacao + 30) STORED,
  situacao           situacao_multa NOT NULL DEFAULT 'aberta',
  CONSTRAINT uq_multa_auto      UNIQUE (auto_infracao),
  CONSTRAINT ck_multa_fator     CHECK (fator IN (1,2,3,5,10,20,60)
                                       AND (fator = 1 OR gravidade = 'gravissima')),
  CONSTRAINT ck_multa_notif     CHECK (data_notificacao >=
                                       (data_hora_infracao AT TIME ZONE 'America/Sao_Paulo')::date),
  CONSTRAINT ck_multa_indicada  CHECK (situacao <> 'indicada' OR motorista_id IS NOT NULL)
);

CREATE TABLE manutencao (
  manutencao_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  veiculo_id    integer        NOT NULL REFERENCES veiculo ON DELETE RESTRICT,
  tipo          tipo_manutencao NOT NULL,
  data_entrada  date           NOT NULL,
  data_saida    date,                     -- NULL = veículo ainda na oficina
  km_veiculo    integer        NOT NULL,
  descricao     varchar(200)   NOT NULL,
  oficina       varchar(60)    NOT NULL,
  custo         numeric(10,2)  NOT NULL DEFAULT 0,
  CONSTRAINT ck_manut_datas CHECK (data_saida IS NULL OR data_saida >= data_entrada),
  CONSTRAINT ck_manut_km    CHECK (km_veiculo >= 0),
  CONSTRAINT ck_manut_custo CHECK (custo >= 0),
  CONSTRAINT ex_manut_veiculo EXCLUDE USING gist
    (veiculo_id WITH =, daterange(data_entrada, data_saida, '[]') WITH &&)
);

COMMENT ON TABLE viagem IS 'Registro de uso: quem dirigia qual veículo e quando.';
COMMENT ON COLUMN multa.motorista_id IS 'Preenchido manualmente ou pelo gatilho trg_multa_identifica.';
