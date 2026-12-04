DO $$ BEGIN
 IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='novashop_backup') THEN
  CREATE ROLE novashop_backup LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
 END IF;
END $$;
REVOKE ALL ON DATABASE novashop_oltp,novashop_olap,airflow_meta FROM novashop_backup;
GRANT CONNECT ON DATABASE novashop_olap TO novashop_backup;
