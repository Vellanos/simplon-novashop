"""Prépare uniquement les configurations locales de lecture du dashboard."""
import json
from pathlib import Path
import secrets
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from database_roles import credentials
from backup import write_private,pgpass_line

if __name__=='__main__':
 values=credentials();home=ROOT/'.local/monitoring';home.mkdir(parents=True,exist_ok=True,mode=0o700)
 airflow_file=ROOT/'.local/airflow/simple_auth_manager_passwords.json.generated'
 accounts=json.loads(airflow_file.read_text())
 user='nova_monitor'
 if user not in accounts:
  accounts[user]=secrets.token_urlsafe(32)
  write_private(airflow_file,json.dumps(accounts))
 config={'airflow':{'base_url':'http://127.0.0.1:'+values['AIRFLOW_PORT'],'username':user,'password':accounts[user]},'postgres':{'host':'127.0.0.1','port':values['POSTGRES_PORT'],'dbname':'novashop_olap','user':'nova_demo_bob'},'passfile':str(home/'.pgpass')}
 write_private(home/'config.json',json.dumps(config,indent=2))
 write_private(home/'.pgpass',pgpass_line('127.0.0.1',values['POSTGRES_PORT'],'novashop_olap','nova_demo_bob',values['ANALYST_PASSWORD']))
 print('Configurations locales viewer Airflow et analyst OLAP prêtes ; aucune valeur sensible affichée')
