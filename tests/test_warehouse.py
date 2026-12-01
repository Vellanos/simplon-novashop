"""Tests OLTP/OLAP dans deux bases temporaires ; aucun lot 2 métier."""
import os
from pathlib import Path
import sys
import uuid
import psycopg
from psycopg import sql
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import warehouse as w

@pytest.fixture
def databases():
 suffix=uuid.uuid4().hex[:12];source='novashop_wh_src_'+suffix;target='novashop_wh_dst_'+suffix
 admin=os.environ['POSTGRES_USER'];created=[]
 try:
  with w.connect('postgres',admin,autocommit=True) as conn:
   for database,owner in [(source,'novashop_etl'),(target,'novashop_dbt')]:
    conn.execute(sql.SQL('CREATE DATABASE {} OWNER {}').format(sql.Identifier(database),sql.Identifier(owner)));created.append(database)
    conn.execute(sql.SQL('REVOKE ALL ON DATABASE {} FROM PUBLIC').format(sql.Identifier(database)))
   conn.execute(sql.SQL('GRANT CONNECT ON DATABASE {} TO novashop_etl').format(sql.Identifier(target)))
  with w.connect(source) as conn:conn.execute((ROOT/'sql/01_oltp.sql').read_text())
  w.initialize(target)
  with w.connect(source) as conn:
   conn.execute("INSERT INTO categories VALUES (1,'Catégorie initiale','2024-01-01',DEFAULT)")
   conn.execute("INSERT INTO clients VALUES (1,'CLIENT','Alice','alice@example.com',NULL,'Adresse','Ville','01234','2000-01-01','2024-01-01',DEFAULT)")
   conn.execute("INSERT INTO produits VALUES (1,'Produit',1,12.25,'2024-01-01',DEFAULT)")
   conn.execute("INSERT INTO ventes VALUES (1,'2024-01-01',1,1,2,24.50,DEFAULT)")
  yield source,target
 finally:
  with w.connect('postgres',admin,autocommit=True) as conn:
   for database in reversed(created):conn.execute(sql.SQL('DROP DATABASE {}').format(sql.Identifier(database)))

def state(database,schema):
 with w.connect(database) as conn:
  return {table:conn.execute(sql.SQL('SELECT * FROM {}.{} ORDER BY {}').format(sql.Identifier(schema),sql.Identifier(table),sql.Identifier(columns[0]))).fetchall() for table,columns in w.COLUMNS.items()}

def test_transfer_atomic_coherent_empty_and_permissions(databases,tmp_path):
 source,target=databases;log=tmp_path/'log.csv';before=state(source,'public')
 assert w.transfer(source,target,log)==dict(categories=1,clients=1,produits=1,ventes=1)
 assert state(target,'staging')==before and state(source,'public')==before
 with w.connect(target) as conn:
  assert not conn.execute("SELECT has_schema_privilege(current_user,'snapshots','USAGE')").fetchone()[0]
  conn.execute("CREATE FUNCTION staging.reject_test() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'test transaction'; END $$")
  conn.execute('CREATE TRIGGER reject_test BEFORE INSERT ON staging.clients FOR EACH ROW EXECUTE FUNCTION staging.reject_test()')
 with pytest.raises(RuntimeError):w.transfer(source,target,log)
 assert state(target,'staging')==before
 with w.connect(target) as conn:
  conn.execute('DROP TRIGGER reject_test ON staging.clients');conn.execute('DROP FUNCTION staging.reject_test()')
 def concurrent_change():
  with w.connect(source) as conn:conn.execute("UPDATE categories SET libelle='Nouvelle catégorie' WHERE categorie_id=1")
 w.transfer(source,target,log,after_read=concurrent_change)
 assert state(target,'staging')==before
 with w.connect(target,'novashop_dbt') as conn:
  assert conn.execute("SELECT has_table_privilege(current_user,'staging.clients','SELECT')").fetchone()[0]
  assert not conn.execute("SELECT has_table_privilege(current_user,'staging.clients','INSERT')").fetchone()[0]
  conn.execute('CREATE TABLE snapshots.temoin (id integer)');conn.execute('INSERT INTO snapshots.temoin VALUES (1)')
  conn.execute('CREATE TABLE marts.temoin (id integer)');conn.execute('INSERT INTO marts.temoin VALUES (1)')
 with w.connect(source) as conn:conn.execute('TRUNCATE ventes,produits,clients,categories')
 assert not any(w.transfer(source,target,log).values())
 with w.connect(target,'novashop_dbt') as conn:
  assert conn.execute('SELECT count(*) FROM snapshots.temoin').fetchone()[0]==1
  assert conn.execute('SELECT count(*) FROM marts.temoin').fetchone()[0]==1

def test_dbt_stability_and_immutable_facts(databases,tmp_path):
 source,target=databases;log=tmp_path/'log.csv';artifacts=tmp_path/'dbt'
 w.pipeline(source,target,log,artifacts)
 with w.connect(target,'novashop_dbt') as conn:
  initial=conn.execute('SELECT * FROM marts.fct_ventes ORDER BY vente_id').fetchall()
  versions=conn.execute('SELECT * FROM snapshots.snap_clients ORDER BY dbt_scd_id').fetchall()
  product_versions=conn.execute('SELECT * FROM snapshots.snap_produits ORDER BY dbt_scd_id').fetchall()
  assert conn.execute('SELECT count(*) FROM marts.dim_date').fetchone()[0]==1
  assert conn.execute('SELECT count(*) FROM marts.fct_ventes f JOIN marts.dim_client d USING(client_sk) WHERE d.est_courant').fetchone()[0]==1
 # Les seules métadonnées source ne doivent pas déclencher une nouvelle version.
 with w.connect(source) as conn:
  conn.execute('UPDATE clients SET updated_at=clock_timestamp(),date_traitement=clock_timestamp()')
  conn.execute('UPDATE produits SET updated_at=clock_timestamp(),date_traitement=clock_timestamp()')
 w.pipeline(source,target,log,artifacts)
 with w.connect(target,'novashop_dbt') as conn:
  assert conn.execute('SELECT * FROM snapshots.snap_clients ORDER BY dbt_scd_id').fetchall()==versions
  assert conn.execute('SELECT * FROM snapshots.snap_produits ORDER BY dbt_scd_id').fetchall()==product_versions
  assert conn.execute('SELECT * FROM marts.fct_ventes ORDER BY vente_id').fetchall()==initial
 with w.connect(source) as conn:
  conn.execute("UPDATE clients SET adresse='Autre adresse'")
  conn.execute('UPDATE produits SET prix=13.25')
  conn.execute("UPDATE categories SET libelle='Libellé actuel'")
  conn.execute('UPDATE ventes SET montant=99 WHERE vente_id=1')
  conn.execute("INSERT INTO ventes VALUES (2,'2024-01-03',1,1,1,12.25,DEFAULT)")
 w.pipeline(source,target,log,artifacts)
 with w.connect(target,'novashop_dbt') as conn:
  assert conn.execute('SELECT * FROM marts.fct_ventes WHERE vente_id=1').fetchall()==initial
  assert conn.execute('SELECT count(*) FROM snapshots.snap_clients').fetchone()[0]==2
  assert conn.execute('SELECT count(*) FROM snapshots.snap_produits').fetchone()[0]==2
  assert str(conn.execute('SELECT prix FROM marts.dim_produit WHERE est_courant').fetchone()[0])=='13.25'
  assert str(conn.execute('SELECT prix FROM marts.dim_produit WHERE NOT est_courant').fetchone()[0])=='12.25'
  assert conn.execute('SELECT count(*) FROM marts.dim_date').fetchone()[0]==3
  assert conn.execute('SELECT count(*) FROM marts.fct_ventes f JOIN marts.dim_client c USING(client_sk) JOIN marts.dim_produit p USING(produit_sk) WHERE f.vente_id=2 AND c.est_courant AND p.est_courant').fetchone()[0]==1
  assert conn.execute('SELECT libelle FROM marts.dim_categorie').fetchone()[0]=='Libellé actuel'
