GRANT USAGE ON SCHEMA public,staging,snapshots,marts TO novashop_backup;
GRANT SELECT ON ALL TABLES IN SCHEMA public,staging,snapshots,marts TO novashop_backup;
GRANT SELECT ON ALL SEQUENCES IN SCHEMA public,staging,snapshots,marts TO novashop_backup;
ALTER DEFAULT PRIVILEGES FOR ROLE novashop_etl,novashop_dbt,engineer,nova_demo_alice GRANT SELECT ON TABLES TO novashop_backup;
ALTER DEFAULT PRIVILEGES FOR ROLE novashop_etl,novashop_dbt,engineer,nova_demo_alice GRANT SELECT ON SEQUENCES TO novashop_backup;
ALTER DEFAULT PRIVILEGES FOR ROLE novashop_etl,novashop_dbt,engineer,nova_demo_alice GRANT USAGE ON SCHEMAS TO novashop_backup;
