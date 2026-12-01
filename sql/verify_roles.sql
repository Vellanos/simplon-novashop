BEGIN READ ONLY;
SELECT rolname,rolcanlogin,rolinherit,rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls
FROM pg_roles WHERE rolname IN ('engineer','analyst','nova_demo_alice','nova_demo_bob') ORDER BY 1;
SELECT member.rolname AS membre,parent.rolname AS role_herite,m.admin_option,m.inherit_option,m.set_option
FROM pg_auth_members m JOIN pg_roles member ON member.oid=m.member JOIN pg_roles parent ON parent.oid=m.roleid
WHERE member.rolname IN ('engineer','analyst','nova_demo_alice','nova_demo_bob') ORDER BY 1,2;
SELECT r.rolname,d.datname,has_database_privilege(r.oid,d.oid,'CONNECT') AS connexion,
 has_database_privilege(r.oid,d.oid,'CREATE') AS creation_schema,has_database_privilege(r.oid,d.oid,'TEMP') AS temporaire
FROM pg_roles r CROSS JOIN pg_database d
WHERE r.rolname IN ('nova_demo_alice','nova_demo_bob') AND d.datname IN ('novashop_oltp','novashop_olap','airflow_meta') ORDER BY 1,2;
SELECT n.nspname,r.rolname,has_schema_privilege(r.oid,n.oid,'USAGE') AS usage,has_schema_privilege(r.oid,n.oid,'CREATE') AS creation
FROM pg_namespace n CROSS JOIN pg_roles r
WHERE n.nspname IN ('public','staging','snapshots','marts') AND r.rolname IN ('nova_demo_alice','nova_demo_bob') ORDER BY 1,2;
SELECT pg_get_userbyid(d.defaclrole) AS createur,coalesce(n.nspname,'tous schemas') AS schema,d.defaclobjtype,d.defaclacl
FROM pg_default_acl d LEFT JOIN pg_namespace n ON n.oid=d.defaclnamespace
WHERE pg_get_userbyid(d.defaclrole) IN ('novashop_etl','novashop_dbt','engineer','nova_demo_alice') ORDER BY 1,2,3;
COMMIT;
