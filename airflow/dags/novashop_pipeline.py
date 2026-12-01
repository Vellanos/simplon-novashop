"""Orchestration des commandes existantes dans leurs environnements dédiés."""
from datetime import datetime,timedelta
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
from zoneinfo import ZoneInfo
from airflow.sdk import DAG,Param,task,get_current_context
from airflow.sdk.exceptions import AirflowSkipException
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
from alerts import failure_callback
from journal import log_entry,now

def command(arguments,lot=None):
 context=get_current_context();ti=context['task_instance']
 environment={**os.environ,'NOVASHOP_DAG_ID':ti.dag_id,'NOVASHOP_TASK_ID':ti.task_id,'NOVASHOP_RUN_ID':context['run_id'],'NOVASHOP_TRY_NUMBER':str(ti.try_number)}
 if lot is not None:environment['NOVASHOP_LOT']=str(lot)
 start=now()
 try:result=subprocess.run([str(ROOT/'scripts/novashop'),*map(str,arguments)],cwd=ROOT,env=environment,capture_output=True,text=True)
 except OSError:result=subprocess.CompletedProcess(args=[],returncode=127,stdout='',stderr='')
 if result.returncode:
  # Les ETL journalisent déjà leurs erreurs ; compléter seulement si nécessaire.
  path=ROOT/('logs/airflow_demo/etl_log.csv' if ti.dag_id=='novashop_error_demo' else 'logs/etl_log.csv')
  found=False
  if path.exists():
   with path.open() as stream:
    for row in csv.DictReader(stream):
     if row['pipeline']==ti.dag_id and row['etape']==ti.task_id and row['statut']=='error':
      try:message=json.loads(row['message'])
      except ValueError:continue
      if message.get('dag_run')==context['run_id'] and message.get('tentative')==str(ti.try_number):found=True
  if not found:log_entry(path,ti.task_id,lot,start,'error',0,0,{'code_retour':result.returncode,'dag_run':context['run_id'],'tentative':str(ti.try_number)},'orchestration',pipeline=ti.dag_id,step=ti.task_id,source='commande.'+str(arguments[0]),target='commande.'+str(arguments[0]))
  raise RuntimeError('La commande de cette étape a échoué ; consulter les statuts techniques.')
 return result.stdout.strip()

with DAG('novashop_pipeline',schedule='0 8 * * *',start_date=datetime(2026,1,1,tzinfo=ZoneInfo('Europe/Paris')),catchup=False,max_active_runs=1,default_args={'retries':1,'retry_delay':timedelta(seconds=30),'on_failure_callback':failure_callback},params={'replay_lot':Param(None,type=['null','integer'],minimum=1)},tags=['novashop']) as dag:
 @task(task_id='detect_lot')
 def detect_lot():
  replay=get_current_context()['params'].get('replay_lot')
  output=command(['lot-detect']+(['--replay',replay] if replay is not None else []))
  lot=json.loads(output.splitlines()[-1])
  if lot is None:raise AirflowSkipException('Aucun nouveau lot')
  return lot
 @task(task_id='csv_to_oltp')
 def csv_to_oltp(lot):command(['etl',lot],lot)
 @task(task_id='oltp_to_staging')
 def oltp_to_staging(lot):command(['staging'],lot)
 @task(task_id='dbt_snapshots')
 def dbt_snapshots(lot):command(['dbt-snapshot'],lot)
 @task(task_id='dbt_models')
 def dbt_models(lot):command(['dbt-run'],lot)
 @task(task_id='dbt_tests')
 def dbt_tests(lot):command(['dbt-test'],lot)
 @task(task_id='validate_lot')
 def validate_lot(lot):command(['lot-validate','--lot',lot],lot)
 lot=detect_lot()
 first=csv_to_oltp(lot);second=oltp_to_staging(lot);third=dbt_snapshots(lot);fourth=dbt_models(lot);fifth=dbt_tests(lot);last=validate_lot(lot)
 first >> second >> third >> fourth >> fifth >> last

with DAG('novashop_error_demo',schedule=None,start_date=datetime(2026,1,1,tzinfo=ZoneInfo('Europe/Paris')),catchup=False,max_active_runs=1,default_args={'retries':0,'on_failure_callback':failure_callback},tags=['novashop','demonstration']) as demo:
 @task(task_id='controlled_failure')
 def controlled_failure():command(['airflow-demo-command'])
 controlled_failure()
