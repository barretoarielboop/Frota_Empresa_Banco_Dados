-- =====================================================================
-- 04_carga.sql — carga dos CSVs gerados por dados/gerar_dados.py
-- Executar a partir da raiz do repositório:  psql -d frota_db -f sql/04_carga.sql
-- Os gatilhos ficam ATIVOS durante a carga: todo registro passa pelas
-- mesmas validações de uma inserção comum.
-- =====================================================================
SET search_path TO frota, public;
\timing on
\copy veiculo (placa,renavam,marca,modelo,ano_fabricacao,combustivel,capacidade_tanque,categoria_exigida,intervalo_revisao_km,data_aquisicao) FROM 'dados/veiculo.csv' CSV HEADER
\copy motorista (nome,cpf,cnh_numero,cnh_categoria,cnh_validade,data_admissao) FROM 'dados/motorista.csv' CSV HEADER
\copy viagem (veiculo_id,motorista_id,saida,chegada,km_saida,km_chegada,origem,destino) FROM 'dados/viagem.csv' CSV HEADER
\copy abastecimento (veiculo_id,motorista_id,data_hora,combustivel,litros,preco_litro,km_odometro,posto) FROM 'dados/abastecimento.csv' CSV HEADER
\copy multa (auto_infracao,veiculo_id,data_hora_infracao,enquadramento,descricao,gravidade,fator,data_notificacao,situacao) FROM 'dados/multa.csv' CSV HEADER
\copy manutencao (veiculo_id,tipo,data_entrada,data_saida,km_veiculo,descricao,oficina,custo) FROM 'dados/manutencao.csv' CSV HEADER
\timing off
ANALYZE;
SELECT 'veiculo' AS tabela, count(*) FROM veiculo UNION ALL
SELECT 'motorista', count(*) FROM motorista UNION ALL
SELECT 'viagem', count(*) FROM viagem UNION ALL
SELECT 'abastecimento', count(*) FROM abastecimento UNION ALL
SELECT 'multa', count(*) FROM multa UNION ALL
SELECT 'manutencao', count(*) FROM manutencao;
