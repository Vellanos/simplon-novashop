"""Prépare uniquement les configurations locales de lecture du dashboard."""
import json
from pathlib import Path
import secrets
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from database_roles import credentials
from backup import write_private,pgpass_line

def prepare_accounts(path):
 """Crée les seuls comptes locaux nécessaires, sans changer les valeurs existantes."""
 path=Path(path)
 accounts=json.loads(path.read_text()) if path.exists() else {}
 changed=False
 for user in ['admin','nova_monitor']:
  if user not in accounts:
   accounts[user]=secrets.token_urlsafe(32);changed=True
 if changed:write_private(path,json.dumps(accounts))
 return accounts

if __name__=='__main__':
 values=credentials();home=ROOT/'.local/monitoring';home.mkdir(parents=True,exist_ok=True,mode=0o700)
 airflow_file=ROOT/'.local/airflow/simple_auth_manager_passwords.json.generated'
 accounts=prepare_accounts(airflow_file)
 user='nova_monitor'
 config={'airflow':{'base_url':'http://127.0.0.1:'+values['AIRFLOW_PORT'],'username':user,'password':accounts[user]},'postgres':{'host':'127.0.0.1','port':values['POSTGRES_PORT'],'dbname':'novashop_olap','user':'nova_demo_bob'},'passfile':str(home/'.pgpass')}
 write_private(home/'config.json',json.dumps(config,indent=2))
 write_private(home/'.pgpass',pgpass_line('127.0.0.1',values['POSTGRES_PORT'],'novashop_olap','nova_demo_bob',values['ANALYST_PASSWORD']))
 print('Configurations locales viewer Airflow et analyst OLAP prêtes ; aucune valeur sensible affichée')
