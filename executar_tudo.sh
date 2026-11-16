#!/usr/bin/env bash
# Recria o banco do zero, carrega os dados e executa todos os testes.
# Uso: ./executar_tudo.sh   (requer PostgreSQL 16+, psql e python3 com psycopg2)
set -euo pipefail
export PGDATABASE=frota_db
mkdir -p evidencias/logs evidencias/planos
psql -d postgres -q -c "DROP DATABASE IF EXISTS frota_db" -c "CREATE DATABASE frota_db"
psql -q -c "ALTER DATABASE frota_db SET timezone TO 'America/Sao_Paulo'"
python3 dados/gerar_dados.py dados
for f in sql/01_schema.sql sql/02_regras.sql sql/03_indices_views.sql; do
  psql -q -v ON_ERROR_STOP=1 -f "$f"
done
psql -v ON_ERROR_STOP=1 -f sql/04_carga.sql            2>&1 | tee evidencias/logs/04_carga.log
psql -f testes/05_testes.sql                            > evidencias/logs/05_testes.log 2>&1
psql -f testes/06_demo_restricoes.sql                   > evidencias/logs/06_demo.log 2>&1
python3 testes/07_benchmark_indices.py "${PGHOST:-localhost}" "${PGUSER:-postgres}" "${PGPASSWORD:-postgres}" \
                                                        | tee evidencias/logs/07_benchmark.log
psql -f sql/08_consultas.sql                            > evidencias/logs/08_consultas.log 2>&1
grep -E "TOTAL" evidencias/logs/05_testes.log
python3 testes/09_concorrencia.py | tee evidencias/logs/09_concorrencia.log
python3 evidencias/gerar_figuras.py
