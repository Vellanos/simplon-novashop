"""Connexions TCP authentifiées ; écritures métier annulées, objets de test dédiés nettoyés."""
from pathlib import Path
import sys
import uuid
import psycopg
from psycopg import sql
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import database_roles as roles

@pytest.mark.parametrize('database',['novashop_oltp','novashop_olap'])
def test_engineer_crud_ddl(database):
 conn=roles.connect(database,'engineer')
 schema='public' if database=='novashop_oltp' else 'marts'
 name='access_probe_'+uuid.uuid4().hex[:12];relation=sql.Identifier(schema,name)
 try:
  identity=conn.execute('SELECT session_user,current_user').fetchone()
  assert identity==('nova_demo_alice','nova_demo_alice')
  conn.execute(sql.SQL('CREATE TABLE {} (id integer primary key,value text)').format(relation))
  conn.execute(sql.SQL("INSERT INTO {} VALUES (1,'test')").format(relation))
  assert conn.execute(sql.SQL('SELECT count(*) FROM {}').format(relation)).fetchone()[0]==1
  conn.execute(sql.SQL("UPDATE {} SET value='modification' WHERE id=1").format(relation))
  conn.execute(sql.SQL('DELETE FROM {} WHERE id=1').format(relation))
  conn.execute(sql.SQL('ALTER TABLE {} ADD COLUMN extra integer').format(relation))
  conn.execute(sql.SQL('DROP TABLE {}').format(relation))
  existing='public.clients' if database=='novashop_oltp' else 'marts.dim_client'
  assert conn.execute('SELECT count(*) FROM '+existing).fetchone()[0]>0
  conn.execute('ALTER TABLE '+existing+' ADD COLUMN __access_probe integer')
  conn.execute('ALTER TABLE '+existing+' DROP COLUMN __access_probe')
  # DROP effectif sur un objet métier existant, annulé immédiatement.
  leaf='public.ventes' if database=='novashop_oltp' else 'marts.fct_ventes'
  conn.execute('DROP TABLE '+leaf)
 finally:conn.rollback();conn.close()

@pytest.mark.parametrize('group',['engineer','analyst'])
def test_no_global_admin_attributes(group):
 with roles.connect('novashop_olap',group) as conn:
  assert conn.execute('SELECT rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls FROM pg_roles WHERE rolname=current_user').fetchone()==(False,)*5
  assert not conn.execute("SELECT pg_has_role(current_user,'novashop_airflow','MEMBER')").fetchone()[0]

@pytest.mark.parametrize('group,database',[('analyst','novashop_oltp'),('analyst','airflow_meta'),('engineer','airflow_meta')])
def test_forbidden_connections(group,database):
 with pytest.raises(psycopg.OperationalError) as caught:roles.connect(database,group)
 # libpq signale les refus CONNECT au démarrage comme OperationalError, sans SQLSTATE.
 assert 'permission denied for database' in str(caught.value) and 'CONNECT privilege' in str(caught.value)
 assert caught.value.sqlstate in (None,'42501')

def test_analyst_reads_all_olap_objects():
 with roles.connect('novashop_olap','analyst') as conn:
  assert conn.execute('SELECT session_user').fetchone()[0]=='nova_demo_bob'
  for schema,tables in {'staging':['clients','categories','produits','ventes'],'snapshots':['snap_clients','snap_produits'],'marts':['dim_client','dim_produit','dim_categorie','dim_date','fct_ventes']}.items():
   for table in tables:assert conn.execute(sql.SQL('SELECT count(*) FROM {}').format(sql.Identifier(schema,table))).fetchone()[0]>=0

@pytest.mark.parametrize('statement',[
 'INSERT INTO marts.dim_categorie SELECT * FROM marts.dim_categorie LIMIT 1',
 'UPDATE marts.dim_categorie SET libelle=libelle WHERE false',
 'DELETE FROM marts.dim_categorie WHERE false',
 'CREATE TABLE marts.__forbidden_probe (id integer)',
 'ALTER TABLE marts.dim_categorie ADD COLUMN __forbidden_probe integer',
 'DROP TABLE marts.dim_categorie',
 'TRUNCATE marts.dim_categorie',
 'CREATE TEMP TABLE __forbidden_probe (id integer)',
 'CREATE SCHEMA __forbidden_probe',
 'GRANT engineer TO nova_demo_bob',
 'ALTER ROLE nova_demo_bob SUPERUSER',
 'ALTER ROLE nova_demo_bob CREATEROLE',
 'SET ROLE engineer',
 'SET ROLE novashop_etl',
 'SET ROLE novashop_dbt',
])
def test_analyst_permission_denied(statement):
 conn=roles.connect('novashop_olap','analyst')
 try:
  with pytest.raises(psycopg.errors.InsufficientPrivilege) as caught:conn.execute(statement)
  assert caught.value.sqlstate=='42501'
 finally:conn.rollback();conn.close()

@pytest.mark.parametrize('owner',['novashop_etl','novashop_dbt'])
def test_engineer_cannot_assume_technical_identity(owner):
 conn=roles.connect('novashop_olap','engineer')
 try:
  with pytest.raises(psycopg.errors.InsufficientPrivilege):conn.execute(sql.SQL('SET ROLE {}').format(sql.Identifier(owner)))
 finally:conn.rollback();conn.close()

@pytest.mark.parametrize('creator',['novashop_etl','novashop_dbt','engineer','nova_demo_alice'])
def test_future_tables_views_sequences(creator):
 values=roles.credentials()
 if creator in ('novashop_etl','novashop_dbt'):
  key='ETL_PASSWORD' if creator=='novashop_etl' else 'DBT_PASSWORD'
  create=lambda:psycopg.connect(host='127.0.0.1',port=values['POSTGRES_PORT'],dbname='novashop_olap',user=creator,password=values[key])
 else:create=lambda:roles.connect('novashop_olap','engineer')
 schema='staging' if creator=='novashop_etl' else 'marts'
 prefix='access_probe_'+uuid.uuid4().hex[:12]
 table=sql.Identifier(schema,prefix);view=sql.Identifier(schema,prefix+'_view');sequence=sql.Identifier(schema,prefix+'_seq')
 created=False
 try:
  with create() as conn:
   if creator=='engineer':conn.execute('SET ROLE engineer')
   conn.execute(sql.SQL('CREATE TABLE {} (id integer)').format(table));conn.execute(sql.SQL('INSERT INTO {} VALUES (1)').format(table))
   conn.execute(sql.SQL('CREATE VIEW {} AS SELECT * FROM {}').format(view,table))
   conn.execute(sql.SQL('CREATE SEQUENCE {}').format(sequence))
  created=True
  with roles.connect('novashop_olap','analyst') as conn:
   assert conn.execute(sql.SQL('SELECT * FROM {}').format(table)).fetchall()==[(1,)]
   assert conn.execute(sql.SQL('SELECT * FROM {}').format(view)).fetchall()==[(1,)]
   conn.execute(sql.SQL('SELECT last_value FROM {}').format(sequence)).fetchone()
  for function in ['nextval','setval']:
   conn=roles.connect('novashop_olap','analyst')
   try:
    statement='SELECT nextval(%s::regclass)' if function=='nextval' else 'SELECT setval(%s::regclass,2)'
    with pytest.raises(psycopg.errors.InsufficientPrivilege):conn.execute(statement,(schema+'.'+prefix+'_seq',))
   finally:conn.rollback();conn.close()
  conn=roles.connect('novashop_olap','engineer')
  try:
   conn.execute(sql.SQL('ALTER TABLE {} ADD COLUMN extra integer').format(table))
   conn.execute(sql.SQL('DROP VIEW {}').format(view))
   conn.execute(sql.SQL('DROP TABLE {}').format(table))
   conn.execute(sql.SQL('ALTER SEQUENCE {} INCREMENT BY 2').format(sequence))
   conn.execute(sql.SQL('DROP SEQUENCE {}').format(sequence))
  finally:conn.rollback();conn.close()
 finally:
  if created:
   with create() as conn:
    if creator=='engineer':conn.execute('SET ROLE engineer')
    conn.execute(sql.SQL('DROP VIEW {}').format(view));conn.execute(sql.SQL('DROP TABLE {}').format(table));conn.execute(sql.SQL('DROP SEQUENCE {}').format(sequence))

def test_new_schema_default_usage():
 name='access_probe_'+uuid.uuid4().hex[:12]
 created=False
 try:
  with roles.connect('novashop_olap','engineer') as conn:
   conn.execute('SET ROLE engineer')
   conn.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(name)))
   conn.execute(sql.SQL('CREATE TABLE {} (id integer)').format(sql.Identifier(name,'probe')))
   conn.execute(sql.SQL('INSERT INTO {} VALUES (1)').format(sql.Identifier(name,'probe')))
  created=True
  with roles.connect('novashop_olap','analyst') as conn:assert conn.execute(sql.SQL('SELECT * FROM {}').format(sql.Identifier(name,'probe'))).fetchall()==[(1,)]
 finally:
  if created:
   with roles.connect('novashop_olap','engineer') as conn:conn.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(name)))

def test_setup_idempotent_no_secret_rotation():
 env=(ROOT/'.env').read_bytes()
 roles.setup()
 assert env==(ROOT/'.env').read_bytes()
 for group in roles.USERS:
  with roles.connect('novashop_olap',group) as conn:assert conn.execute('SELECT 1').fetchone()==(1,)

def test_groups_nologin_and_membership_options():
 with roles.connect('novashop_olap','engineer') as conn:
  assert conn.execute("SELECT rolname,rolcanlogin FROM pg_roles WHERE rolname IN ('engineer','analyst') ORDER BY rolname").fetchall()==[('analyst',False),('engineer',False)]
  memberships=conn.execute("SELECT owner.rolname,m.admin_option,m.inherit_option,m.set_option FROM pg_auth_members m JOIN pg_roles owner ON owner.oid=m.roleid JOIN pg_roles member ON member.oid=m.member WHERE member.rolname='engineer' ORDER BY 1").fetchall()
  assert memberships==[('novashop_dbt',False,True,False),('novashop_etl',False,True,False)]
