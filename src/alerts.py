"""Notification d'échec définitif : HTTP standard, sans détails de connexion."""
from datetime import datetime
import json
import os
import re
import urllib.request
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

def label(value):return re.sub(r'[^A-Za-z0-9_.-]','_',str(value))[:120]

def notify(context,opener=None):
 # Aucun texte brut d'exception : il pourrait contenir une URI ou un mot de passe.
 try:
  ti=context['task_instance'];lot=None
  try:lot=ti.xcom_pull(task_ids='detect_lot')
  except Exception:pass
  if type(lot) is not int:lot=None
  moment=datetime.now(ZoneInfo('Europe/Paris')).isoformat()
  exception=context.get('exception');kind=type(exception).__name__ if exception else 'EchecTechnique'
  payload={'text':f"Pipeline : {label(ti.dag_id)}\nÉtape : {label(ti.task_id)}\nDate : {moment}\nLot : {lot if lot is not None else 'indisponible'}\nErreur : échec définitif ({label(kind)}). Consulter les statuts techniques locaux."}
  url=os.environ.get('SLACK_WEBHOOK_URL','').strip()
  if not url:return 'non_configure'
  parsed=urlparse(url)
  if parsed.scheme!='https' or parsed.hostname!='hooks.slack.com':return 'configuration_invalide'
  request=urllib.request.Request(url,data=json.dumps(payload,ensure_ascii=False).encode(),headers={'Content-Type':'application/json'},method='POST')
  with (opener or urllib.request.urlopen)(request,timeout=10) as response:
   if response.status!=200 or response.read().decode().strip()!='ok':return 'erreur_http'
  return 'envoye_non_confirme'
 except Exception:
  return 'envoi_impossible'

def failure_callback(context):
 status=notify(context)
 print('Notification Slack : '+status+' ; erreur initiale conservée.')
 # Une notification ne doit jamais lever une nouvelle erreur de callback.
 try:
  from pathlib import Path
  from journal import log_entry,now
  ti=context['task_instance']
  relative='logs/airflow_demo/etl_log.csv' if ti.dag_id=='novashop_error_demo' else 'logs/etl_log.csv'
  log_entry(Path(__file__).resolve().parents[1]/relative,'notification',None,now(),'skip' if status=='non_configure' else 'ok' if status=='envoye_non_confirme' else 'error',0,0,{'notification':status},'slack',pipeline=ti.dag_id,step=ti.task_id,source='airflow.failure_callback',target='slack.notification')
 except Exception:
  print('Trace de notification indisponible ; erreur initiale conservée.')
