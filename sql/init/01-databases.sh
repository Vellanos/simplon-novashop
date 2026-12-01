#!/usr/bin/env bash
set -euo pipefail
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres \
  --set=etl_password="$ETL_PASSWORD" --set=dbt_password="$DBT_PASSWORD" --set=airflow_password="$AIRFLOW_PASSWORD" <<'SQL'
CREATE ROLE novashop_etl LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD :'etl_password';
CREATE ROLE novashop_dbt LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD :'dbt_password';
CREATE ROLE novashop_airflow LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD :'airflow_password';
CREATE DATABASE novashop_oltp OWNER novashop_etl;
CREATE DATABASE novashop_olap OWNER novashop_dbt;
CREATE DATABASE airflow_meta OWNER novashop_airflow;
REVOKE ALL ON DATABASE postgres FROM PUBLIC;
REVOKE ALL ON DATABASE template1 FROM PUBLIC;
REVOKE ALL ON DATABASE novashop_oltp FROM PUBLIC;
REVOKE ALL ON DATABASE novashop_olap FROM PUBLIC;
REVOKE ALL ON DATABASE airflow_meta FROM PUBLIC;
GRANT CONNECT ON DATABASE novashop_olap TO novashop_etl;
SQL
for db in novashop_oltp novashop_olap airflow_meta; do
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$db" -c 'REVOKE ALL ON SCHEMA public FROM PUBLIC;'
done
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname novashop_olap -c 'GRANT USAGE, CREATE ON SCHEMA public TO novashop_etl;'
