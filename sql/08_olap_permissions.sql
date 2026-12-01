REVOKE ALL ON SCHEMA public, staging, snapshots, marts FROM PUBLIC, analyst, nova_demo_bob;
GRANT USAGE, CREATE ON SCHEMA public, staging, snapshots, marts TO engineer;
GRANT USAGE ON SCHEMA public, staging, snapshots, marts TO analyst;
REVOKE ALL ON ALL TABLES IN SCHEMA public, staging, snapshots, marts FROM PUBLIC, analyst, nova_demo_bob;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public, staging, snapshots, marts FROM PUBLIC, analyst, nova_demo_bob;
GRANT SELECT ON ALL TABLES IN SCHEMA public, staging, snapshots, marts TO analyst;
-- SELECT seul ne donne pas nextval/setval, contrairement à USAGE/UPDATE.
GRANT SELECT ON ALL SEQUENCES IN SCHEMA public, staging, snapshots, marts TO analyst;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public, staging, snapshots, marts TO engineer;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public, staging, snapshots, marts TO engineer;
-- Défauts des créateurs réels, globaux dans cette base pour couvrir les nouveaux schémas.
ALTER DEFAULT PRIVILEGES FOR ROLE novashop_etl, novashop_dbt, engineer, nova_demo_alice GRANT SELECT ON TABLES TO analyst;
ALTER DEFAULT PRIVILEGES FOR ROLE novashop_etl, novashop_dbt, engineer, nova_demo_alice GRANT SELECT ON SEQUENCES TO analyst;
ALTER DEFAULT PRIVILEGES FOR ROLE novashop_etl, novashop_dbt, engineer, nova_demo_alice GRANT USAGE ON SCHEMAS TO analyst;
ALTER DEFAULT PRIVILEGES FOR ROLE novashop_etl, novashop_dbt, engineer, nova_demo_alice REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE novashop_etl, novashop_dbt, engineer, nova_demo_alice GRANT ALL PRIVILEGES ON TABLES TO engineer;
ALTER DEFAULT PRIVILEGES FOR ROLE novashop_etl, novashop_dbt, engineer, nova_demo_alice GRANT ALL PRIVILEGES ON SEQUENCES TO engineer;
