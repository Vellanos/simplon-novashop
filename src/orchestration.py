"""Points d'entrée utilisés par Airflow ; les ETL conservent leur logique métier."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys
import lots
from etl import read_csv,COLUMNS
from journal import log_entry,now
ROOT=lots.ROOT

def event(step,status,message,lot=None,start=None):
 log_entry(ROOT/'logs/etl_log.csv',step,lot,start or now(),status,0,0,message,'orchestration',pipeline='novashop_pipeline',step=step,source='sources' if step=='detect_lot' else 'novashop_olap',target='suivi_lots')

def initialize():
 if lots.STATE.exists():print('Suivi déjà initialisé ; état conservé');return
 sys.path.insert(0,str(ROOT/'scripts'))
 from validate_history import capture
 expected=json.loads((ROOT/'.local/history_validation/relance.json').read_text())
 actual=capture('airflow_initialisation')
 assert actual['volumes']==expected['volumes'] and actual['empreintes_oltp']==expected['empreintes_oltp'] and actual['empreintes_olap']==expected['empreintes_olap']
 with lots.locked() as path:
  if path.exists():raise RuntimeError('Suivi créé simultanément')
  lots.save(path,{'last_validated':2,'last_fingerprints':lots.fingerprints(ROOT/'sources',2),'pending':None})
 print('Dernier lot validé initialisé à 2 après vérification réelle')

def detect(replay=None):
 start=now()
 try:
  def validate(lot):
   for table,columns in COLUMNS.items():
    path=ROOT/f'sources/lot{lot}/{table}.csv'
    if lot==1 and table=='ventes' and not path.exists():continue
    read_csv(path,columns)
  lot=lots.select(replay=replay,validate=validate)
  event('detect_lot','skip' if lot is None else 'ok',{'raison':'aucun nouveau lot' if lot is None else 'lot sélectionné','lot':lot},lot,start)
  return lot
 except Exception as exc:
  event('detect_lot','error',{'erreur':type(exc).__name__,'raison':str(exc) if isinstance(exc,lots.LotError) else 'structure CSV ou lecture invalide'},start=start)
  raise RuntimeError('Détection impossible : lot absent, incomplet, modifié ou ordre invalide') from None

def validate(lot):
 start=now()
 try:
  import warehouse as w
  # Les tests finaux doivent avoir réussi avant la mise à jour du suivi.
  results=json.loads((ROOT/'dbt/target/run_results.json').read_text())['results']
  if not results or not all(r['unique_id'].startswith('test.') and r['status']=='pass' for r in results):raise ValueError('Tests dbt finaux non confirmés')
  with w.connect('novashop_oltp') as source,w.connect('novashop_olap','novashop_dbt') as target:
   for table in COLUMNS:
    origin=source.execute('SELECT * FROM public.'+table+' ORDER BY 1').fetchall()
    stage=target.execute('SELECT * FROM staging.'+table+' ORDER BY 1').fetchall()
    if origin!=stage:raise ValueError('Staging différent de la source')
   for entity,key in [('clients','client_id'),('produits','produit_id')]:
    count=source.execute('SELECT count(*) FROM '+entity).fetchone()[0]
    current=target.execute('SELECT count(*),count(DISTINCT '+key+') FROM snapshots.snap_'+entity+' WHERE dbt_valid_to IS NULL').fetchone()
    if current!=(count,count):raise ValueError('Versions courantes incohérentes')
   origin=source.execute('SELECT vente_id,quantite,montant FROM ventes ORDER BY vente_id').fetchall()
   facts=target.execute('SELECT vente_id,quantite,montant FROM marts.fct_ventes ORDER BY vente_id').fetchall()
   if origin!=facts:raise ValueError('Faits différents des ventes')
  lots.validate_complete(lot)
  event('validate_lot','ok',{'lot':lot,'validation':'réussie'},lot,start)
 except Exception as exc:
  event('validate_lot','error',{'lot':lot,'erreur':type(exc).__name__},lot,start)
  raise RuntimeError('Validation finale impossible ; lot non validé') from None

def demonstration():
 # Aucun accès PostgreSQL ; journal de démonstration distinct.
 log_entry(ROOT/'logs/airflow_demo/etl_log.csv','controlled_failure',None,now(),'error',0,0,{'raison':'erreur volontaire contrôlée'},'demonstration',pipeline='novashop_error_demo',step='controlled_failure',source='demonstration.controlee',target='aucune_donnee_metier')
 raise RuntimeError('Erreur volontaire contrôlée, sans modification métier')

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('command',choices=['init','detect','validate','demo']);parser.add_argument('--lot',type=int);parser.add_argument('--replay',type=int);args=parser.parse_args()
 try:
  if args.command=='init':initialize()
  elif args.command=='detect':
   lot=detect(args.replay);print('null' if lot is None else lot)
  elif args.command=='validate':validate(args.lot)
  else:demonstration()
 except Exception:
  print('Commande orchestration en échec ; consulter le statut journalisé.')
  raise SystemExit(1)
