-- Configuration de cluster ciblée ; exécutée par l'administrateur NovaShop.
DO $$
BEGIN
 IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='engineer') THEN CREATE ROLE engineer NOLOGIN; END IF;
 IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='analyst') THEN CREATE ROLE analyst NOLOGIN; END IF;
 IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='nova_demo_alice') THEN CREATE ROLE nova_demo_alice LOGIN; END IF;
 IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='nova_demo_bob') THEN CREATE ROLE nova_demo_bob LOGIN; END IF;
END $$;
ALTER ROLE engineer NOLOGIN INHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
ALTER ROLE analyst NOLOGIN INHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
ALTER ROLE nova_demo_alice LOGIN INHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
ALTER ROLE nova_demo_bob LOGIN INHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
-- INHERIT permet ALTER/DROP sur les objets possédés. SET et ADMIN restent interdits.
GRANT novashop_etl, novashop_dbt TO engineer WITH INHERIT TRUE, SET FALSE, ADMIN FALSE;
GRANT engineer TO nova_demo_alice WITH INHERIT TRUE, SET TRUE, ADMIN FALSE;
GRANT analyst TO nova_demo_bob WITH INHERIT TRUE, SET TRUE, ADMIN FALSE;
REVOKE ALL ON DATABASE novashop_oltp, novashop_olap, airflow_meta FROM PUBLIC, engineer, analyst, nova_demo_alice, nova_demo_bob;
GRANT CONNECT ON DATABASE novashop_oltp, novashop_olap TO engineer;
GRANT CONNECT ON DATABASE novashop_olap TO analyst;
