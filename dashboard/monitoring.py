"""Sources de supervision en lecture seule et formules centralisées, sans Streamlit."""
import csv
from datetime import datetime,timedelta,timezone
import json
from pathlib import Path
import urllib.parse
import urllib.request
import psycopg
ROOT=Path(__file__).resolve().parents[1]
CONFIG=ROOT/'.local/monitoring/config.json'
SLO={'success':99.0,'duration':300.0,'reject':1.0,'delay':24.0,'full_age':168.0,'partial_age':24.0}
NAMES={'success':'Réussite des pipelines','duration':'Durée maximale du pipeline','reject':'Rejets ETL','delay':'Délai maximal après détection','full_age':'Âge sauvegarde complète','partial_age':'Âge sauvegarde partielle'}
UNITS={'success':'%','duration':'s','reject':'%','delay':'h','full_age':'h','partial_age':'h'}

def moment(value):
 try:
  result=datetime.fromisoformat(str(value).replace('Z','+00:00'))
  return result.replace(tzinfo=timezone.utc) if result.tzinfo is None else result.astimezone(timezone.utc)
 except (ValueError,TypeError):return None

def number(value):
 try:
  result=float(value)
  return result if __import__('math').isfinite(result) and result>=0 else None
 except (ValueError,TypeError):return None

def in_period(value,days,now):
 stamp=moment(value)
 return stamp is not None and stamp<=now and (days is None or stamp>=now-timedelta(days=days))

def result(key,value,reason=''):
 if value is None:return {'name':NAMES[key],'value':None,'unit':UNITS[key],'slo':SLO[key],'status':'Non mesurable','reason':reason}
 good=value>=SLO[key] if key=='success' else value<=SLO[key]
 return {'name':NAMES[key],'value':value,'unit':UNITS[key],'slo':SLO[key],'status':'Conforme' if good else 'Non conforme','reason':reason}

def read_csv(path,columns):
 path=Path(path)
 try:
  with path.open(encoding='utf-8',newline='') as stream:
   reader=csv.DictReader(stream)
   if not reader.fieldnames or not set(columns)<=set(reader.fieldnames):return None,'Journal absent, vide ou colonnes invalides'
   rows=[];invalid=0
   for row in reader:
    if None in row or any(row.get(c) is None for c in columns):invalid+=1;continue
    rows.append(row)
   return rows,(f'{invalid} lignes mal formées ignorées' if invalid else '')
 except (OSError,csv.Error,UnicodeError):return None,'Journal indisponible ou illisible'

def airflow_runs(config=None):
 try:
  config=config or json.loads(CONFIG.read_text());settings=config['airflow'];base=settings['base_url']
  parsed=urllib.parse.urlparse(base)
  if parsed.hostname!='127.0.0.1' or parsed.scheme!='http':raise ValueError('Interface locale requise')
  payload={'username':settings['username'],'password':settings['password']}
  request=urllib.request.Request(base+'/auth/token',data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'},method='POST')
  with urllib.request.urlopen(request,timeout=4) as response:session=json.load(response)['access_token']
  def get(path):
   request=urllib.request.Request(base+path,headers={'Authorization':'Bearer '+session})
   with urllib.request.urlopen(request,timeout=4) as response:return json.load(response)
  rows=[];offset=0
  while True:
   page=get('/api/v2/dags/novashop_pipeline/dagRuns?limit=100&offset='+str(offset));batch=page['dag_runs']
   for item in batch:
    ident=item['dag_run_id'];conf=item.get('conf') or {}
    if conf.get('monitoring_scope')=='test' or ident.startswith(('test__','isolated__')):continue
    instances=get('/api/v2/dags/novashop_pipeline/dagRuns/'+urllib.parse.quote(ident,safe='')+'/taskInstances?limit=100')['task_instances']
    detection=next((task.get('state') for task in instances if task['task_id']=='detect_lot'),None)
    state='skipped' if item['state']=='success' and detection=='skipped' else item['state']
    rows.append({'run_id':ident,'state':state,'start':item.get('start_date'),'end':item.get('end_date')})
   offset+=len(batch)
   if not batch or offset>=page['total_entries']:break
  return rows,''
 except Exception:return None,'API Airflow indisponible ou accès viewer non configuré'

def dwh(config=None):
 try:
  config=config or json.loads(CONFIG.read_text())
  with psycopg.connect(**config['postgres'],passfile=config['passfile'],connect_timeout=4,options='-c default_transaction_read_only=on') as conn:
   conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
   volumes={table:conn.execute('SELECT count(*) FROM marts.'+table).fetchone()[0] for table in ['dim_client','dim_produit','dim_categorie','dim_date','fct_ventes']}
   for entity in ['client','produit']:
    current,historical=conn.execute('SELECT count(*) filter (where est_courant),count(*) filter (where NOT est_courant) FROM marts.dim_'+entity).fetchone()
    volumes[entity+'_courantes']=current;volumes[entity+'_historiques']=historical
  return volumes,''
 except Exception:return None,'OLAP indisponible ou accès analyst non configuré'

def json_file(path):
 try:
  value=json.loads(Path(path).read_text())
  if not isinstance(value,dict):return None,'Suivi des lots mal formé'
  return value,''
 except (OSError,ValueError):return None,'Suivi des lots indisponible ou illisible'

def rejection(etl,days,now):
 if etl is None:return result('reject',None,'Journal ETL indisponible'),[]
 latest={};invalid=False
 for row in etl:
  relevant=(row.get('pipeline')=='novashop_pipeline' and row.get('etape')=='csv_to_oltp') or (row.get('pipeline')=='novashop_csv_oltp' and row.get('etape','').startswith('load_'))
  if not relevant or not in_period(row.get('date_traitement'),days,now):continue
  try:message=json.loads(row.get('message','{}'))
  except (ValueError,TypeError):invalid=True;continue
  if not isinstance(message,dict):invalid=True;continue
  scope=message.get('dag_run') or message.get('execution')
  if not scope:invalid=True;continue
  if str(scope).startswith(('test__','isolated__')):continue
  key=(str(scope),row.get('fichier_entree'),row.get('cible'))
  if key not in latest or moment(row['date_traitement'])>=moment(latest[key]['date_traitement']):latest[key]=row
 total=0;bad=0;trend=[]
 for row in latest.values():
  count=number(row.get('lignes_traitees'));rejected=number(row.get('lignes_rejetees'))
  if count is None or rejected is None or not count.is_integer() or not rejected.is_integer() or rejected>count:invalid=True;continue
  if row.get('statut')=='skip':continue
  total+=count;bad+=rejected
  trend.append({'date':moment(row['date_traitement']),'taux_rejet':100*rejected/count if count else None})
 if invalid:return result('reject',None,'Compteurs ou identifiants ETL incomplets'),trend
 return result('reject',100*bad/total if total else None,'' if total else 'Aucune ligne ETL mesurable sur la période'),trend

def measure(runs,etl,backups,state,days=30,now=None):
 now=now or datetime.now(timezone.utc)
 metrics={};selected=[] if runs is None else [r for r in runs if in_period(r.get('start'),days,now) and not str(r.get('run_id','')).startswith(('test__','isolated__')) and r.get('dag_id','novashop_pipeline')=='novashop_pipeline']
 terminal=[r for r in selected if r['state'] in ('success','failed')]
 successes=sum(r['state']=='success' for r in terminal)
 metrics['success']=result('success',100*successes/len(terminal) if terminal else None,'API indisponible' if runs is None else '' if terminal else 'Aucune exécution complète mesurable ; les skipped sont exclus')
 durations=[];duration_invalid=False
 for row in selected:
  begin=moment(row.get('start'));end=moment(row.get('end'))
  duration=(end-begin).total_seconds() if begin and end else None
  row['duration']=duration
  if row['state'] in ('success','failed'):
   if duration is None or duration<0:duration_invalid=True
   else:durations.append(duration)
 metrics['duration']=result('duration',max(durations) if durations and not duration_invalid else None,'Dates de début/fin manquantes ou aucune exécution complète' if not durations or duration_invalid else 'Maximum des exécutions complètes de la période, attente et retries inclus')
 metrics['reject'],rejections=rejection(etl,days,now)
 delays=[];delay_invalid=False
 detections=(state or {}).get('detections',{})
 if not isinstance(detections,dict):detections={};delay_invalid=True
 for entry in detections.values():
  if not isinstance(entry,dict):delay_invalid=True;continue
  if not in_period(entry.get('detected_at'),days,now):continue
  begin=moment(entry.get('detected_at'));end=moment(entry.get('validated_at')) if entry.get('validated_at') else now
  if end is None or end<begin:delay_invalid=True
  else:delays.append((end-begin).total_seconds()/3600)
 metrics['delay']=result('delay',max(delays) if delays and not delay_invalid else None,'Nouveaux lots seulement ; âge courant si en attente' if delays else 'Suivi des lots indisponible' if state is None else 'Aucun nouveau lot horodaté ; relances du lot 2 exclues, historique non reconstitué')
 for key,kind in [('full_age','full'),('partial_age','snapshots')]:
  success=[] if backups is None else [moment(r.get('heure_fin')) for r in backups if r.get('type_sauvegarde')==kind and r.get('statut')=='ok' and moment(r.get('heure_fin'))]
  last=max(success) if success else None;age=(now-last).total_seconds()/3600 if last else None
  metrics[key]=result(key,age if age is not None and age>=0 else None,'Dernier succès connu, calculé maintenant hors filtre' if age is not None and age>=0 else 'Aucune sauvegarde réussie datée disponible')
 return {'metrics':metrics,'runs':selected,'rejections':rejections,'counts':{status:sum(r['state']==status for r in selected) for status in ['success','failed','skipped','running','queued']}}

def collect(days=30):
 errors=[];runs,error=airflow_runs()
 if error:errors.append(error)
 etl,error=read_csv(ROOT/'logs/etl_log.csv',['date_traitement','pipeline','etape','lignes_traitees','lignes_rejetees','statut','message'])
 if error:errors.append(error)
 backups,error=read_csv(ROOT/'logs/backup_log.csv',['type_sauvegarde','heure_fin','statut','date_traitement','taille_octets','duree_s'])
 if error:errors.append(error)
 state,error=json_file(ROOT/'.local/orchestration/lots.json')
 if error:errors.append(error)
 volumes,error=dwh()
 if error:errors.append(error)
 now=datetime.now(timezone.utc);report=measure(runs,etl,backups,state,days,now)
 report['etl_errors']=[{'date':r.get('date_traitement'),'etape':r.get('etape'),'statut':'error'} for r in etl or [] if r.get('statut')=='error' and r.get('pipeline') in ('novashop_pipeline','novashop_csv_oltp','novashop_oltp_olap') and in_period(r.get('date_traitement'),days,now)]
 report.update(volumes=volumes,errors=errors,backups=[r for r in backups or [] if in_period(r.get('date_traitement'),days,now)],last_backups={kind:max((r.get('heure_fin') for r in backups or [] if r.get('type_sauvegarde')==kind and r.get('statut')=='ok' and moment(r.get('heure_fin'))),key=moment,default=None) for kind in ['full','snapshots']},refreshed=now.isoformat())
 return report
