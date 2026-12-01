"""Contrôle des connexions techniques, sans données métier ni secrets affichés."""
import os
import psycopg

checks = [("novashop_etl", "ETL_PASSWORD", "novashop_oltp"), ("novashop_etl", "ETL_PASSWORD", "novashop_olap"), ("novashop_dbt", "DBT_PASSWORD", "novashop_olap"), ("novashop_airflow", "AIRFLOW_PASSWORD", "airflow_meta")]
for user, password_var, database in checks:
    with psycopg.connect(host="127.0.0.1", port=os.environ["POSTGRES_PORT"], dbname=database, user=user, password=os.environ[password_var], connect_timeout=5) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT current_database(), current_user")
            print("Connexion OK :", *cur.fetchone())

# Un compte technique ne doit pas administrer le cluster ni accéder aux bases étrangères.
for user, password_var, database in checks:
    with psycopg.connect(host="127.0.0.1", port=os.environ["POSTGRES_PORT"], dbname=database, user=user, password=os.environ[password_var], connect_timeout=5) as conn:
        row = conn.execute("SELECT rolsuper, rolcreatedb, rolcreaterole FROM pg_roles WHERE rolname = current_user").fetchone()
        assert row == (False, False, False), "Privilèges administrateur inattendus"
        forbidden = ["airflow_meta"] if user == "novashop_etl" else (["novashop_oltp", "airflow_meta"] if user == "novashop_dbt" else ["novashop_oltp", "novashop_olap"])
        for other in forbidden:
            assert not conn.execute("SELECT has_database_privilege(current_user, %s, 'CONNECT')", (other,)).fetchone()[0], "Droit CONNECT inattendu"
print("Isolation des comptes techniques : OK")
