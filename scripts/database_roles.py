"""Configuration reproductible et connexions de démonstration, sans secret affiché."""
import argparse
import os
from pathlib import Path
import secrets
import subprocess
import sys
import psycopg
from psycopg import sql
ROOT=Path(__file__).resolve().parents[1]
USERS={'engineer':('nova_demo_alice','ENGINEER_PASSWORD'),'analyst':('nova_demo_bob','ANALYST_PASSWORD')}

def credentials():
 values={}
 for line in (ROOT/'.env').read_text().splitlines():
  key,sep,value=line.partition('=')
  if sep:values[key]=value
 return values

def connect(database,group=None,**options):
 values=credentials()
 user,key=USERS[group] if group else (values['POSTGRES_USER'],'POSTGRES_PASSWORD')
 return psycopg.connect(host='127.0.0.1',port=values['POSTGRES_PORT'],dbname=database,user=user,password=values[key],connect_timeout=5,**options)

def setup():
 values=credentials();created=[]
 with connect('postgres') as conn:
  for group,(user,key) in USERS.items():
   exists=bool(conn.execute('SELECT 1 FROM pg_roles WHERE rolname=%s',(user,)).fetchone())
   if exists and not values.get(key):raise RuntimeError('Secret local manquant pour un compte existant ; restauration nécessaire')
   if not exists:created.append(group)
 # Génération uniquement si les champs locaux sont absents/vides ; aucune rotation de compte existant.
 changes={key:secrets.token_urlsafe(32) for group,(user,key) in USERS.items() if not values.get(key)}
 if changes:
  path=ROOT/'.env';lines=path.read_text().splitlines();seen=set()
  for index,line in enumerate(lines):
   key=line.partition('=')[0]
   if key in changes:lines[index]=key+'='+changes[key];seen.add(key)
  lines += [key+'='+value for key,value in changes.items() if key not in seen]
  path.write_text('\n'.join(lines)+'\n');path.chmod(0o600)
  values.update(changes)
 with connect('postgres') as conn:
  conn.execute((ROOT/'sql/06_access_roles.sql').read_text())
  for group in created:
   user,key=USERS[group]
   conn.execute(sql.SQL('ALTER ROLE {} PASSWORD {}').format(sql.Identifier(user),sql.Literal(values[key])))
 for database,script in [('novashop_oltp','07_oltp_permissions.sql'),('novashop_olap','08_olap_permissions.sql')]:
  with connect(database) as conn:conn.execute((ROOT/'sql'/script).read_text())
 print('Rôles, appartenances, ACL et privilèges par défaut configurés ; secrets non affichés.')

def psql(group,database):
 values=credentials();user,key=USERS[group]
 subprocess.run(['psql','-h','127.0.0.1','-p',values['POSTGRES_PORT'],'-U',user,'-d',database],env={**os.environ,'PGPASSWORD':values[key]},check=True)

def verify():
 with connect('novashop_olap','engineer') as conn:
  cursor=conn.execute((ROOT/'sql/verify_roles.sql').read_text())
  while True:
   if cursor.description:
    print(' | '.join(column.name for column in cursor.description))
    for row in cursor.fetchall():print(' | '.join(map(str,row)))
   if not cursor.nextset():break

def demo():
 verify()
 with connect('novashop_olap','analyst') as conn:
  print('Lecture analyst :',conn.execute('SELECT session_user,count(*) FROM marts.fct_ventes GROUP BY session_user').fetchone())
 conn=connect('novashop_olap','analyst')
 try:
  try:conn.execute('UPDATE marts.dim_categorie SET libelle=libelle WHERE false')
  except psycopg.errors.InsufficientPrivilege:print('Écriture analyst refusée : SQLSTATE 42501')
  else:raise RuntimeError('Écriture analyst autorisée de manière inattendue')
 finally:conn.rollback();conn.close()
 try:connect('novashop_oltp','analyst')
 except psycopg.OperationalError as exc:
  if 'permission denied for database' not in str(exc):raise
  print('Connexion analyst OLTP refusée par PostgreSQL : CONNECT absent')
 else:raise RuntimeError('Connexion analyst OLTP autorisée de manière inattendue')
 for database,schema in [('novashop_oltp','public'),('novashop_olap','marts')]:
  conn=connect(database,'engineer')
  try:
   existing='public.clients' if database=='novashop_oltp' else 'marts.dim_client'
   print('Lecture engineer '+database+' :',conn.execute('SELECT count(*) FROM '+existing).fetchone()[0])
   name=sql.Identifier(schema,'__access_demo_probe')
   conn.execute(sql.SQL('CREATE TABLE {} (id integer)').format(name))
   conn.execute(sql.SQL('INSERT INTO {} VALUES (1)').format(name))
   conn.execute(sql.SQL('UPDATE {} SET id=2').format(name))
   conn.execute(sql.SQL('DELETE FROM {}').format(name))
   conn.execute(sql.SQL('ALTER TABLE {} ADD COLUMN valeur text').format(name))
   conn.execute(sql.SQL('DROP TABLE {}').format(name))
   print('Engineer '+database+' : SELECT métier et CREATE/INSERT/UPDATE/DELETE/ALTER/DROP testés, transaction annulée')
  finally:conn.rollback();conn.close()

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('command',choices=['setup','psql','verify','demo']);parser.add_argument('--role',choices=list(USERS));parser.add_argument('--database',default='novashop_olap');args=parser.parse_args()
 try:
  if args.command=='setup':setup()
  elif args.command=='verify':verify()
  elif args.command=='demo':demo()
  elif args.role:psql(args.role,args.database)
  else:raise ValueError('Rôle requis')
 except Exception:
  print('Commande de permissions en échec ; aucun détail sensible affiché.')
  raise SystemExit(1)
