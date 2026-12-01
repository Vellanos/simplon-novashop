"""Chargement CSV vers OLTP : validation individuelle et transactions par fichier."""
import argparse
import csv
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
import json
import os
from pathlib import Path
import re
import uuid

import pandas as pd
import psycopg
from psycopg import sql

ROOT=Path(__file__).resolve().parents[1]
COLUMNS={
 'categories':['categorie_id','libelle','updated_at'],
 'clients':['client_id','nom','prenom','email','telephone','adresse','ville','code_postal','date_naissance','updated_at'],
 'produits':['produit_id','libelle','categorie_id','prix','updated_at'],
 'ventes':['vente_id','date_vente','client_id','produit_id','quantite','montant'],
}
LOG_COLUMNS=['date_traitement','pipeline','etape','fichier_entree','cible','heure_debut','heure_fin','duree_s','lignes_traitees','lignes_rejetees','statut','message']

def now():return datetime.now(timezone.utc)

def clean(value):return ' '.join(value.split())

def integer(value):
 if not re.fullmatch(r'[0-9]+',value) or not 0<int(value)<=2147483647:raise ValueError('entier strictement positif invalide')
 return int(value)

def money(value):
 try:
  number=Decimal(value)
  if not number.is_finite() or number<0 or number!=number.quantize(Decimal('.01')) or number>=Decimal('10000000000'):raise ValueError('montant décimal invalide')
  return number.quantize(Decimal('.01'))
 except (InvalidOperation,ValueError):raise ValueError('montant décimal invalide') from None

def transform(table,raw,today=None):
 row={k:clean(v) for k,v in raw.items()}
 for key in row:
  if key.endswith('_id') or key=='quantite':row[key]=integer(row[key])
  elif key in ('prix','montant'):row[key]=money(row[key])
  elif key=='updated_at':
   try:row[key]=datetime.strptime(row[key],'%Y-%m-%d %H:%M:%S')
   except ValueError:raise ValueError('updated_at invalide') from None
  elif key in ('date_naissance','date_vente'):
   try:row[key]=datetime.strptime(row[key],'%Y-%m-%d').date()
   except ValueError:raise ValueError('date invalide') from None
  elif key!='telephone' and not row[key]:raise ValueError('champ obligatoire vide : '+key)
 if table=='clients':
  row['nom']=row['nom'].upper();row['prenom']=row['prenom'].capitalize();row['email']=row['email'].lower()
  row['telephone']=row['telephone'] or None
  if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',row['email']):raise ValueError('email invalide')
  if not re.fullmatch(r'[0-9]{5}',row['code_postal']):raise ValueError('code postal invalide')
 if table=='produits' and row['prix']<=0:raise ValueError('prix non positif')
 if table=='ventes' and row['date_vente']>(today or date.today()):raise ValueError('date de vente future')
 return row

def read_csv(path,columns):
 # Contrôle préalable pour ne pas accepter silencieusement des lignes tronquées.
 with path.open(encoding='utf-8-sig',newline='') as stream:
  reader=csv.reader(stream,strict=True);header=next(reader,None)
  if header!=columns:raise ValueError('colonnes inattendues')
  if any(len(row)!=len(columns) for row in reader):raise ValueError('structure CSV invalide')
 return pd.read_csv(path,dtype=str,keep_default_na=False,encoding='utf-8-sig').to_dict('records')

def deduplicate(items,key):
 chosen={};duplicates=0
 for raw,row in items:
  previous=chosen.get(row[key])
  if previous is not None:
   duplicates+=1
   # À égalité, la dernière position dans le fichier gagne.
   if row.get('updated_at',datetime.min)<previous[1].get('updated_at',datetime.min):continue
  chosen[row[key]]=(raw,row)
 return list(chosen.values()),duplicates

def validate_relations(conn,table,row):
 relations={'produits':[('categories','categorie_id')],'ventes':[('clients','client_id'),('produits','produit_id')]}
 for parent,key in relations.get(table,[]):
  found=conn.execute(sql.SQL('SELECT 1 FROM {} WHERE {}=%s').format(sql.Identifier(parent),sql.Identifier(key)),(row[key],)).fetchone()
  if not found:raise ValueError('clé étrangère inexistante : '+key)
 if table=='ventes':
  price=conn.execute('SELECT prix FROM produits WHERE produit_id=%s',(row['produit_id'],)).fetchone()[0]
  if abs(row['montant']-row['quantite']*price)>Decimal('.01'):raise ValueError('montant incohérent')

def load_row(conn,table,row):
 columns=COLUMNS[table];pk=columns[0]
 before=conn.execute(sql.SQL('SELECT {} FROM {} WHERE {}=%s').format(sql.SQL(',').join(map(sql.Identifier,columns)),sql.Identifier(table),sql.Identifier(pk)),(row[pk],)).fetchone()
 if before and (table=='ventes' or before==tuple(row[k] for k in columns)):return 'inchangees'
 fields=sql.SQL(',').join(map(sql.Identifier,columns))
 query=sql.SQL('INSERT INTO {} ({}) VALUES ({}) ON CONFLICT ({}) ').format(sql.Identifier(table),fields,sql.SQL(',').join(sql.Placeholder() for _ in columns),sql.Identifier(pk))
 if table=='ventes':query+=sql.SQL('DO NOTHING')
 else:
  assignments=[sql.SQL('{}=EXCLUDED.{}').format(sql.Identifier(k),sql.Identifier(k)) for k in columns[1:]]
  assignments.append(sql.SQL('date_traitement=clock_timestamp()'))
  query+=sql.SQL('DO UPDATE SET ')+sql.SQL(',').join(assignments)
 conn.execute(query,tuple(row[k] for k in columns))
 return 'mises_a_jour' if before else 'inserees'

def log_entry(path,table,lot,start,status,count,rejected,message,database):
 end=now();path.parent.mkdir(parents=True,exist_ok=True)
 record=[end.isoformat(),'novashop_csv_oltp','load_'+table,f'sources/lot{lot}/{table}.csv',database+'.'+table,start.isoformat(),end.isoformat(),round((end-start).total_seconds(),6),count,rejected,status,json.dumps(message,ensure_ascii=False)]
 exists=path.exists() and path.stat().st_size>0
 with path.open('a',encoding='utf-8',newline='') as stream:
  writer=csv.writer(stream)
  if not exists:writer.writerow(LOG_COLUMNS)
  writer.writerow(record)

def run(lot,database='novashop_oltp',source_root=None,log_path=None,reject_dir=None):
 if lot not in (1,2):raise ValueError('lot attendu : 1 ou 2')
 source_root=Path(source_root or ROOT/'sources');log_path=Path(log_path or ROOT/'logs/etl_log.csv');reject_dir=Path(reject_dir or ROOT/'rejects')
 run_id=now().strftime('%Y%m%dT%H%M%S%f')+'_'+uuid.uuid4().hex[:8];results={}
 start_connection=now()
 try:
  connection=psycopg.connect(host='127.0.0.1',port=os.environ['POSTGRES_PORT'],dbname=database,user='novashop_etl',password=os.environ['ETL_PASSWORD'],connect_timeout=5)
 except Exception as exc:
  log_entry(log_path,'categories',lot,start_connection,'error',0,0,{'execution':run_id,'erreur':type(exc).__name__,'phase':'connexion'},database)
  raise RuntimeError('Connexion PostgreSQL indisponible') from None
 with connection as conn:
  for table,columns in COLUMNS.items():
   start=now();count=0;rejected=[];counters={'execution':run_id,'doublons':0,'inchangees':0,'inserees':0,'mises_a_jour':0}
   path=source_root/f'lot{lot}'/(table+'.csv')
   try:
    if table=='ventes' and lot==1 and not path.exists():
     log_entry(log_path,table,lot,start,'skip',0,0,{'raison':'source ventes absente normalement au lot 1','execution':run_id},database)
     results[table]={**counters,'lues':0,'rejetees':0,'statut':'skip'};continue
    rows=read_csv(path,columns);count=len(rows);valid=[]
    for number,raw in enumerate(rows,2):
     try:valid.append((raw,transform(table,raw)))
     except ValueError as exc:rejected.append({'ligne':number,'donnees':raw,'motif':str(exc)})
    valid,counters['doublons']=deduplicate(valid,columns[0])
    for raw,row in valid:
     try:
      validate_relations(conn,table,row)
      counters[load_row(conn,table,row)]+=1
     except ValueError as exc:rejected.append({'donnees':raw,'motif':str(exc)})
    if rejected:
     reject_dir.mkdir(parents=True,exist_ok=True)
     with (reject_dir/f'lot{lot}_{table}_{run_id}.jsonl').open('x',encoding='utf-8') as stream:
      for item in rejected:stream.write(json.dumps({'lot':lot,'fichier':table+'.csv','execution':run_id,**item},ensure_ascii=False)+'\n')
    conn.commit()
    log_entry(log_path,table,lot,start,'ok',count,len(rejected),counters,database)
    results[table]={**counters,'lues':count,'rejetees':len(rejected),'statut':'ok'}
   except Exception as exc:
    conn.rollback()
    log_entry(log_path,table,lot,start,'error',count,len(rejected),{'execution':run_id,'erreur':type(exc).__name__,'transaction':'annulee'},database)
    raise RuntimeError('Échec ETL : '+table+' ('+type(exc).__name__+')') from None
 return results

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('lot',type=int,choices=[1,2]);args=parser.parse_args()
 try:print(json.dumps(run(args.lot),ensure_ascii=False))
 except Exception:
  print('Échec ETL ; consulter le journal sans identifiants de connexion.')
  raise SystemExit(1)
