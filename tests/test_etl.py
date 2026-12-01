import csv
from datetime import datetime
from decimal import Decimal
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import uuid

import psycopg
from psycopg import sql
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import etl

def sample(table,lot=2):return etl.read_csv(ROOT/f'sources/lot{lot}/{table}.csv',etl.COLUMNS[table])[0].copy()

def connection(database,user='novashop_etl',admin=False,**options):
 return psycopg.connect(host='127.0.0.1',port=os.environ['POSTGRES_PORT'],dbname=database,user=os.environ['POSTGRES_USER'] if admin else user,password=os.environ['POSTGRES_PASSWORD'] if admin else os.environ['ETL_PASSWORD'],**options)

@pytest.fixture
def isolated():
 name='novashop_etl_test_'+uuid.uuid4().hex[:12]
 with connection('postgres',admin=True,autocommit=True) as conn:
  conn.execute(sql.SQL('CREATE DATABASE {} OWNER novashop_etl').format(sql.Identifier(name)))
  conn.execute(sql.SQL('REVOKE ALL ON DATABASE {} FROM PUBLIC').format(sql.Identifier(name)))
 try:
  with connection(name) as conn:conn.execute((ROOT/'sql/01_oltp.sql').read_text())
  yield name
 finally:
  with connection('postgres',admin=True,autocommit=True) as conn:conn.execute(sql.SQL('DROP DATABASE {}').format(sql.Identifier(name)))

@pytest.mark.parametrize('table,column,value',[
 ('clients','email','invalide'),('clients','code_postal','1234'),('clients','code_postal','AB123'),('clients','date_naissance','2024-02-30'),('clients','updated_at','incorrect'),('clients','client_id','0'),('categories','libelle',' '),('categories','categorie_id','abc'),('produits','prix','-1'),('produits','prix','abc'),('produits','prix','NaN'),('produits','prix','1.001'),('produits','prix','0'),('ventes','quantite','0'),('ventes','quantite','-1'),('ventes','quantite','1.5'),('ventes','date_vente','2099-01-01'),('ventes','date_vente','2024-02-30')])
def test_invalid(table,column,value):
 row=sample(table);row[column]=value
 with pytest.raises(ValueError):etl.transform(table,row)

def test_normalization():
 row=sample('clients');row.update(nom='  du pont ',prenom=' ALICE  ',email='ALICE@EXAMPLE.COM',code_postal='01234',telephone='')
 actual=etl.transform('clients',row)
 assert (actual['nom'],actual['prenom'],actual['email'],actual['code_postal'],actual['telephone'])==('DU PONT','Alice','alice@example.com','01234',None)
 assert actual['updated_at']==datetime.strptime(row['updated_at'],'%Y-%m-%d %H:%M:%S')

def test_deduplicate():
 rows=[({},dict(client_id=1,updated_at=datetime(2024,1,2),nom='A')),({},dict(client_id=1,updated_at=datetime(2024,1,1),nom='B')),({},dict(client_id=1,updated_at=datetime(2024,1,2),nom='C'))]
 chosen,duplicates=etl.deduplicate(rows,'client_id');assert duplicates==2 and chosen[0][1]['nom']=='C'

def snapshot(database):
 with connection(database) as conn:return {t:conn.execute(sql.SQL('SELECT * FROM {} ORDER BY {}').format(sql.Identifier(t),sql.Identifier(cols[0]))).fetchall() for t,cols in etl.COLUMNS.items()}

def test_full_scenario(isolated,tmp_path):
 log=tmp_path/'etl.csv';rejects=tmp_path/'rejects';summaries=[];previous=None;first=None
 for index,lot in enumerate([1,1,2,2]):
  counters=etl.run(lot,isolated,log_path=log,reject_dir=rejects);state=snapshot(isolated)
  assert {t:len(v) for t,v in state.items()}==dict(zip(etl.COLUMNS,[8,500,80,0] if lot==1 else [9,550,85,5000]))
  assert all(r['rejetees']==0 for r in counters.values())
  assert counters['clients']['doublons']==(2 if lot==1 else 3)
  if index in (1,3):
   assert previous==state
   assert all(r['inserees']==r['mises_a_jour']==0 for r in counters.values())
  if index==0:first=state
  if index==2:
   old={r[0]:r for r in first['clients']};new={r[0]:r for r in state['clients']}
   assert sum(old[k][5:8]!=new[k][5:8] for k in old)==40
   assert sum(old[k][1]!=new[k][1] for k in old)==5
   oldp={r[0]:r for r in first['produits']};newp={r[0]:r for r in state['produits']}
   assert sum(oldp[k][2]!=newp[k][2] for k in oldp)==10
  assert all(r[3]==r[3].lower() and len(r[7])==5 for r in state['clients'])
  assert sum(r[4] is None for r in state['clients'])==10
  assert any(r[7].startswith('0') for r in state['clients'])
  summaries.append({'lot':lot,'volumes':{t:len(v) for t,v in state.items()},'compteurs':counters});previous=state
 report=ROOT/'.local/etl-tests';report.mkdir(parents=True,exist_ok=True)
 (report/'scenario.json').write_text(json.dumps(summaries,indent=2));shutil.copy2(log,report/'etl_log.csv')
 assert not rejects.exists()

def write(path,table,rows):
 with path.open('w',newline='',encoding='utf-8') as stream:
  writer=csv.DictWriter(stream,fieldnames=etl.COLUMNS[table]);writer.writeheader();writer.writerows(rows)

def test_rejections_and_money(isolated,tmp_path):
 source=tmp_path/'sources';shutil.copytree(ROOT/'sources/lot1',source/'lot1');lot=source/'lot1'
 clients=etl.read_csv(lot/'clients.csv',etl.COLUMNS['clients']);bad=clients[0].copy();bad.update(client_id='999',email='invalid');write(lot/'clients.csv','clients',clients+[bad])
 products=etl.read_csv(lot/'produits.csv',etl.COLUMNS['produits']);badp=products[0].copy();badp.update(produit_id='999',categorie_id='999');write(lot/'produits.csv','produits',products+[badp])
 price=Decimal(products[0]['prix']);client=clients[0]['client_id'];product=products[0]['produit_id']
 sales=[dict(vente_id=str(i+1),date_vente='2024-01-15',client_id=client,produit_id=product,quantite='1',montant=str(price+delta)) for i,delta in enumerate([Decimal('.01'),Decimal('.02')])]
 sales.append({**sales[0],'vente_id':'3','client_id':'999'})
 sales.append({**sales[0],'vente_id':'4','produit_id':'999'})
 write(lot/'ventes.csv','ventes',sales)
 result=etl.run(1,isolated,source,tmp_path/'log.csv',tmp_path/'rejects')
 assert result['clients']['rejetees']==1 and result['produits']['rejetees']==1
 assert result['ventes']['rejetees']==3 and result['ventes']['inserees']==1
 records=[json.loads(line) for path in (tmp_path/'rejects').glob('*.jsonl') for line in path.read_text().splitlines()]
 assert len(records)==5 and all('donnees' in r and 'motif' in r for r in records)
 # Une vente existante ne doit jamais être modifiée.
 with connection(isolated) as conn:
  row=etl.transform('ventes',{**sales[0],'montant':'0'})
  assert etl.load_row(conn,'ventes',row)=='inchangees'
 etl.run(1,isolated,source,tmp_path/'log.csv',tmp_path/'rejects')
 assert len(list((tmp_path/'rejects').glob('*.jsonl')))==6

def test_missing_and_structure(isolated,tmp_path):
 log=tmp_path/'log.csv';source=tmp_path/'sources';(source/'lot2').mkdir(parents=True)
 with pytest.raises(RuntimeError):etl.run(2,isolated,source,log,tmp_path/'rejects')
 entries=list(csv.DictReader(log.open()));assert entries[-1]['statut']=='error'
 (source/'lot2/categories.csv').write_text('incorrect\nvalue\n')
 with pytest.raises(RuntimeError):etl.run(2,isolated,source,log,tmp_path/'rejects')
 assert list(csv.DictReader(log.open()))[-1]['statut']=='error'

def test_connection_error_logged(tmp_path,monkeypatch):
 def fail(*args,**kwargs):raise psycopg.OperationalError('indisponible')
 monkeypatch.setattr(etl.psycopg,'connect',fail)
 log=tmp_path/'log.csv'
 with pytest.raises(RuntimeError):etl.run(1,log_path=log)
 entry=list(csv.DictReader(log.open()))[-1]
 assert entry['statut']=='error' and json.loads(entry['message'])['phase']=='connexion'
 assert list(entry)==etl.LOG_COLUMNS

def test_technical_error_rolls_back_file(isolated,tmp_path,monkeypatch):
 original=etl.load_row;calls=0
 def fail_second(conn,table,row):
  nonlocal calls
  calls+=1
  if calls==2:raise psycopg.OperationalError('indisponible')
  return original(conn,table,row)
 monkeypatch.setattr(etl,'load_row',fail_second)
 log=tmp_path/'log.csv'
 with pytest.raises(RuntimeError):etl.run(1,isolated,log_path=log,reject_dir=tmp_path/'rejects')
 assert all(not rows for rows in snapshot(isolated).values())
 entry=list(csv.DictReader(log.open()))[-1]
 assert entry['statut']=='error' and json.loads(entry['message'])['transaction']=='annulee'
