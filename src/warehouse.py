"""Transfert cohérent OLTP → staging et exécution ordonnée de dbt."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import uuid
import psycopg
from psycopg import sql
from etl import COLUMNS
from journal import log_entry, now
ROOT=Path(__file__).resolve().parents[1]

def connect(database,role='novashop_etl',**options):
 variable={'novashop_etl':'ETL_PASSWORD','novashop_dbt':'DBT_PASSWORD'}.get(role,'POSTGRES_PASSWORD')
 return psycopg.connect(host='127.0.0.1',port=os.environ['POSTGRES_PORT'],dbname=database,user=role,password=os.environ[variable],connect_timeout=5,**options)

def initialize(database='novashop_olap'):
 with connect(database,os.environ['POSTGRES_USER']) as conn:
  conn.execute((ROOT/'sql/03_olap_permissions.sql').read_text())
 with connect(database) as conn:conn.execute((ROOT/'sql/04_staging.sql').read_text())
 print('Schémas OLAP et permissions initialisés')

def transfer(source='novashop_oltp',target='novashop_olap',log=None,after_read=None):
 log=Path(log or ROOT/'logs/etl_log.csv');start=now();counts={}
 try:
  with connect(source) as origin:
   origin.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
   rows={table:origin.execute(sql.SQL('SELECT * FROM public.{} ORDER BY {}').format(sql.Identifier(table),sql.Identifier(columns[0]))).fetchall() for table,columns in COLUMNS.items()}
   # Point d'injection réservé aux tests d'atomicité et de cohérence.
   if after_read:after_read()
   with connect(target) as destination:
    destination.execute('TRUNCATE staging.ventes, staging.produits, staging.clients, staging.categories')
    with destination.cursor() as cursor:
     for table,columns in COLUMNS.items():
      fields=columns+['date_traitement']
      query=sql.SQL('INSERT INTO staging.{} ({}) VALUES ({})').format(sql.Identifier(table),sql.SQL(',').join(map(sql.Identifier,fields)),sql.SQL(',').join(sql.Placeholder() for _ in fields))
      cursor.executemany(query,rows[table])
      actual=destination.execute(sql.SQL('SELECT count(*) FROM staging.{}').format(sql.Identifier(table))).fetchone()[0]
      if actual!=len(rows[table]):raise RuntimeError('Écart de volumétrie')
      counts[table]=actual
  for table,count in counts.items():
   log_entry(log,table,None,start,'ok',count,0,{'lignes_source':count,'lignes_cible':count},target,pipeline='novashop_oltp_olap',source=source+'.public.'+table,target=target+'.staging.'+table,step='transfer_'+table)
  return counts
 except Exception as exc:
  log_entry(log,'staging',None,start,'error',0,0,{'erreur':type(exc).__name__,'transaction':'annulee'},target,pipeline='novashop_oltp_olap',source=source+'.public',target=target+'.staging',step='transfer_staging')
  raise RuntimeError('Transfert staging en échec') from None

def run_dbt(command,database='novashop_olap',log=None,artifacts=None):
 if command not in ('snapshot','run','test','docs'):raise ValueError('commande dbt non autorisée')
 start=now();log=Path(log or ROOT/'logs/etl_log.csv');artifacts=Path(artifacts or ROOT/'dbt/target');artifacts.mkdir(parents=True,exist_ok=True)
 env={**os.environ,'DBT_DATABASE':database,'DBT_PROFILES_DIR':str(ROOT/'dbt'),'DBT_SEND_ANONYMOUS_USAGE_STATS':'false'}
 args=[str(ROOT/'dbt/.venv/bin/dbt'),'--log-path',str(artifacts/'logs'),command]
 if command=='docs':args.append('generate')
 args+=['--project-dir',str(ROOT/'dbt'),'--target-path',str(artifacts)]
 if command!='docs':(artifacts/'run_results.json').unlink(missing_ok=True)
 result=subprocess.run(args,env=env,capture_output=True,text=True)
 results_file=artifacts/'run_results.json'
 nodes=[]
 if results_file.exists() and command!='docs':nodes=json.loads(results_file.read_text()).get('results',[])
 manifest_file=artifacts/'manifest.json';manifest=json.loads(manifest_file.read_text()) if manifest_file.exists() else {}
 for node in nodes:
  unique=node['unique_id'];definition=manifest.get('nodes',{}).get(unique,{})
  deps=definition.get('depends_on',{}).get('nodes',[]);relations=[]
  for dep in deps:
   parent=manifest.get('nodes',{}).get(dep) or manifest.get('sources',{}).get(dep,{})
   relations.append(parent.get('relation_name') or dep)
  relation=definition.get('relation_name') or unique
  volume=0
  if definition.get('resource_type') in ('model','snapshot') and node['status']=='success':
   with connect(database,'novashop_dbt') as conn:volume=conn.execute(sql.SQL('SELECT count(*) FROM {}.{}').format(sql.Identifier(definition['schema']),sql.Identifier(definition['alias']))).fetchone()[0]
  timings=[t for t in node.get('timing',[]) if t.get('started_at') and t.get('completed_at')]
  node_start=min((datetime.fromisoformat(t['started_at'].replace('Z','+00:00')) for t in timings),default=start)
  node_end=max((datetime.fromisoformat(t['completed_at'].replace('Z','+00:00')) for t in timings),default=now())
  log_entry(log,unique,None,node_start,'ok' if node['status'] in ('success','pass','warn') else 'error',volume,0,{'statut_dbt':node['status'],'volume_relation':volume,'duree_noeud_s':node.get('execution_time',0)},database,pipeline='novashop_oltp_olap',source=';'.join(relations) or database+'.staging',target=relation,step='dbt_'+command+'_'+unique.split('.')[-1],end_time=node_end)
 if result.returncode or not nodes:
  log_entry(log,'dbt',None,start,'error' if result.returncode else 'ok',0,0,{'code_retour':result.returncode},database,pipeline='novashop_oltp_olap',source=database+'.staging',target=database+'.marts',step='dbt_'+command)
 if result.returncode:raise RuntimeError('dbt '+command+' en échec ; aucun détail sensible affiché')
 print('dbt '+command+' : réussi')

def pipeline(source='novashop_oltp',target='novashop_olap',log=None,artifacts=None):
 counts=transfer(source,target,log)
 for command in ('snapshot','run','test'):run_dbt(command,target,log,artifacts)
 return counts

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('command',choices=['init','transfer','snapshot','run','test','docs','all']);args=parser.parse_args()
 try:
  if args.command=='init':initialize()
  elif args.command=='transfer':print(transfer())
  elif args.command=='all':print(pipeline())
  else:run_dbt(args.command)
 except Exception:
  print('Échec entrepôt ; consulter les statuts du journal local.')
  raise SystemExit(1)
