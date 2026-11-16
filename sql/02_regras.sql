-- =====================================================================
-- 02_regras.sql — regras de negócio que dependem de outras tabelas
-- (não expressáveis com CHECK) implementadas como gatilhos.
-- =====================================================================
SET search_path TO frota, public;

-- ---------------------------------------------------------------------
-- R1. VIAGEM: motorista habilitado, CNH válida, veículo disponível e
--     odômetro coerente com a viagem anterior do mesmo veículo.
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_viagem_valida() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  m  motorista%ROWTYPE;
  v  veiculo%ROWTYPE;
  km_anterior integer;
BEGIN
  SELECT * INTO m FROM motorista WHERE motorista_id = NEW.motorista_id;
  -- FOR UPDATE serializa as gravações de viagens do MESMO veículo: uma
  -- segunda sessão espera a primeira terminar e só então lê o odômetro.
  -- Sem isso, duas transações simultâneas não enxergam uma à outra e o
  -- gatilho aceitaria odômetro regressivo (ver testes/09_concorrencia.py).
  SELECT * INTO v FROM veiculo   WHERE veiculo_id   = NEW.veiculo_id FOR UPDATE;
  IF NOT FOUND THEN RETURN NEW; END IF;  -- a FK reportará o erro

  IF NOT m.ativo THEN
    RAISE EXCEPTION 'Motorista % está inativo', m.nome USING ERRCODE = 'P0001';
  END IF;
  IF m.cnh_validade < (NEW.saida AT TIME ZONE 'America/Sao_Paulo')::date THEN
    RAISE EXCEPTION 'CNH de % vencida em % (viagem em %)',
      m.nome, m.cnh_validade, NEW.saida::date USING ERRCODE = 'P0001';
  END IF;
  IF m.cnh_categoria < v.categoria_exigida THEN
    RAISE EXCEPTION 'CNH categoria % não habilita para veículo % (exige %)',
      m.cnh_categoria, v.placa, v.categoria_exigida USING ERRCODE = 'P0001';
  END IF;
  IF TG_OP = 'INSERT' AND v.situacao <> 'ativo' THEN
    RAISE EXCEPTION 'Veículo % indisponível (situação: %)', v.placa, v.situacao
      USING ERRCODE = 'P0001';
  END IF;

  SELECT km_chegada INTO km_anterior
    FROM viagem
   WHERE veiculo_id = NEW.veiculo_id AND saida < NEW.saida
     AND viagem_id IS DISTINCT FROM NEW.viagem_id
   ORDER BY saida DESC LIMIT 1;
  IF km_anterior IS NOT NULL AND NEW.km_saida < km_anterior THEN
    RAISE EXCEPTION 'Odômetro regressivo para %: km_saida % < km_chegada anterior %',
      v.placa, NEW.km_saida, km_anterior USING ERRCODE = 'P0001';
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER trg_viagem_valida
BEFORE INSERT OR UPDATE OF veiculo_id, motorista_id, saida, km_saida ON viagem
FOR EACH ROW EXECUTE FUNCTION fn_viagem_valida();

-- ---------------------------------------------------------------------
-- R2. ABASTECIMENTO: volume ≤ tanque, combustível compatível e
--     odômetro não regressivo em relação ao abastecimento anterior.
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_abastecimento_valida() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  v veiculo%ROWTYPE;
  km_anterior integer;
BEGIN
  SELECT * INTO v FROM veiculo WHERE veiculo_id = NEW.veiculo_id FOR UPDATE;
  IF NOT FOUND THEN RETURN NEW; END IF;

  IF NEW.litros > v.capacidade_tanque THEN
    RAISE EXCEPTION 'Abastecimento de % L excede o tanque de % L do veículo %',
      NEW.litros, v.capacidade_tanque, v.placa USING ERRCODE = 'P0001';
  END IF;

  IF NOT ( (v.combustivel = 'flex'     AND NEW.combustivel IN ('gasolina','etanol'))
        OR (v.combustivel::text = NEW.combustivel::text) ) THEN
    RAISE EXCEPTION 'Combustível % incompatível com veículo % (%)',
      NEW.combustivel, v.placa, v.combustivel USING ERRCODE = 'P0001';
  END IF;

  SELECT km_odometro INTO km_anterior
    FROM abastecimento
   WHERE veiculo_id = NEW.veiculo_id AND data_hora < NEW.data_hora
   ORDER BY data_hora DESC LIMIT 1;
  IF km_anterior IS NOT NULL AND NEW.km_odometro < km_anterior THEN
    RAISE EXCEPTION 'Odômetro regressivo no abastecimento de %: % < %',
      v.placa, NEW.km_odometro, km_anterior USING ERRCODE = 'P0001';
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER trg_abastecimento_valida
BEFORE INSERT OR UPDATE ON abastecimento
FOR EACH ROW EXECUTE FUNCTION fn_abastecimento_valida();

-- ---------------------------------------------------------------------
-- R3. MULTA: identificação automática do condutor.
--     A notificação chega com placa + data/hora. Se o motorista não foi
--     informado, procura a viagem cujo período contém o instante da
--     infração. A restrição EXCLUDE garante no máximo UMA viagem.
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_multa_identifica() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.motorista_id IS NULL THEN
    SELECT vg.motorista_id INTO NEW.motorista_id
      FROM viagem vg
     WHERE vg.veiculo_id = NEW.veiculo_id
       AND vg.periodo @> NEW.data_hora_infracao;
    NEW.condutor_auto := NEW.motorista_id IS NOT NULL;
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER trg_multa_identifica
BEFORE INSERT ON multa
FOR EACH ROW EXECUTE FUNCTION fn_multa_identifica();

-- ---------------------------------------------------------------------
-- R4. MANUTENCAO: veículo na oficina fica indisponível para viagens.
-- ---------------------------------------------------------------------
CREATE FUNCTION fn_manutencao_situacao() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  UPDATE veiculo
     SET situacao = CASE WHEN EXISTS (SELECT 1 FROM manutencao
                                       WHERE veiculo_id = NEW.veiculo_id
                                         AND data_saida IS NULL)
                         THEN 'em_manutencao'::situacao_veiculo
                         ELSE 'ativo'::situacao_veiculo END
   WHERE veiculo_id = NEW.veiculo_id AND situacao <> 'baixado';
  RETURN NULL;
END $$;

CREATE TRIGGER trg_manutencao_situacao
AFTER INSERT OR UPDATE OF data_saida ON manutencao
FOR EACH ROW EXECUTE FUNCTION fn_manutencao_situacao();
