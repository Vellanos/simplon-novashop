"""Lots futurs et alertes simulées : fichiers temporaires, aucun accès métier."""
import csv
import json
from pathlib import Path
import secrets
import sys
from types import SimpleNamespace
from urllib.parse import urlunparse
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import lots
import alerts
from journal import log_entry,LOG_COLUMNS,now

@pytest.fixture
def setup(tmp_path):
 root=tmp_path/'sources';root.mkdir();state=tmp_path/'state.json'
 make_lot(root,2)
 lots.save(state,{'last_validated':2,'last_fingerprints':lots.fingerprints(root,2),'pending':None})
 return root,state

def make_lot(root,number,incomplete=False):
 folder=root/f'lot{number}';folder.mkdir()
 for table in ['clients','categories','produits']+([] if incomplete else ['ventes']):
  (folder/(table+'.csv')).write_text('colonne\n')
 return folder

def test_no_new_lot(setup):
 root,state=setup
 assert lots.select(root,state) is None
 assert lots.load(state)['last_validated']==2

def test_numeric_order_and_missing_gap(setup):
 root,state=setup;make_lot(root,10);make_lot(root,3)
 assert lots.select(root,state)==3
 lots.validate_complete(3,root,state)
 with pytest.raises(lots.LotError,match='intermédiaire'):lots.select(root,state)

def test_gap(setup):
 root,state=setup;make_lot(root,4)
 with pytest.raises(lots.LotError,match='intermédiaire'):lots.select(root,state)

def test_incomplete(setup):
 root,state=setup;make_lot(root,3,incomplete=True)
 with pytest.raises(lots.LotError,match='incomplet'):lots.select(root,state)
 assert lots.load(state).get('pending') is None

@pytest.mark.parametrize('old',[0,1,-1,4])
def test_old_or_unvalidated_replay_refused(setup,old):
 root,state=setup
 with pytest.raises(lots.LotError):lots.select(root,state,replay=old)

def test_latest_replay(setup):
 root,state=setup
 assert lots.select(root,state,replay=2)==2
 lots.validate_complete(2,root,state)
 assert lots.load(state)['last_validated']==2

def test_failure_and_resume(setup):
 root,state=setup;make_lot(root,3)
 assert lots.select(root,state)==3
 # Échec intermédiaire simulé : aucune validation ne s'exécute.
 assert lots.load(state)['last_validated']==2
 assert lots.select(root,state)==3
 lots.validate_complete(3,root,state)
 assert lots.load(state)['last_validated']==3
 assert lots.select(root,state) is None

def test_changed_source_refused(setup):
 root,state=setup;folder=make_lot(root,3)
 lots.select(root,state);(folder/'clients.csv').write_text('autre\n')
 with pytest.raises(lots.LotError):lots.select(root,state)
 with pytest.raises(lots.LotError):lots.validate_complete(3,root,state)
 assert lots.load(state)['last_validated']==2

def test_validation_requires_pending(setup):
 root,state=setup
 with pytest.raises(lots.LotError):lots.validate_complete(3,root,state)

def test_guard(setup):
 root,state=setup
 with pytest.raises(lots.LotError):lots.guard(1,state)
 with pytest.raises(lots.LotError):lots.guard(4,state)
 lots.guard(2,state);lots.guard(3,state)

def test_airflow_journal_identifiers(tmp_path,monkeypatch):
 for key,value in {'NOVASHOP_DAG_ID':'novashop_pipeline','NOVASHOP_TASK_ID':'csv_to_oltp','NOVASHOP_RUN_ID':'test_run','NOVASHOP_TRY_NUMBER':'2','NOVASHOP_LOT':'3'}.items():monkeypatch.setenv(key,value)
 path=tmp_path/'etl.csv'
 for status in ['ok','skip','error']:log_entry(path,'clients',3,now(),status,0,0,{},'test')
 rows=list(csv.DictReader(path.open()))
 assert list(rows[0])==LOG_COLUMNS
 assert all(r['pipeline']=='novashop_pipeline' and r['etape']=='csv_to_oltp' for r in rows)
 assert json.loads(rows[0]['message'])=={'dag_run':'test_run','tentative':'2','lot':'3'}
 assert [r['statut'] for r in rows]==['ok','skip','error']

def context():return {'task_instance':SimpleNamespace(dag_id='novashop_pipeline',task_id='dbt_tests',xcom_pull=lambda **kwargs:2),'exception':RuntimeError(secrets.token_urlsafe(24))}

class Response:
 status=200
 def __enter__(self):return self
 def __exit__(self,*args):pass
 def read(self):return b'ok'

def temporary_url(monkeypatch):
 # Adresse générée uniquement en mémoire ; aucune requête réseau réelle.
 value=urlunparse(('https','hooks.slack.com','/services/'+secrets.token_urlsafe(24),'','',''))
 monkeypatch.setenv('SLACK_WEBHOOK_URL',value)
 return value

def test_slack_unconfigured(monkeypatch):
 monkeypatch.delenv('SLACK_WEBHOOK_URL',raising=False)
 assert alerts.notify(context())=='non_configure'

def test_slack_payload_and_sanitized_error(monkeypatch):
 url=temporary_url(monkeypatch);ctx=context();seen=[]
 def opener(request,timeout):seen.append(json.loads(request.data));assert timeout==10;return Response()
 assert alerts.notify(ctx,opener)=='envoye_non_confirme'
 text=seen[0]['text']
 assert 'novashop_pipeline' in text and 'dbt_tests' in text and 'Lot : 2' in text and 'Date :' in text
 assert url not in text and str(ctx['exception']) not in text

def test_slack_http_failure_preserves_initial(monkeypatch):
 temporary_url(monkeypatch);ctx=context();original=ctx['exception']
 def fail(*args,**kwargs):raise OSError('indisponible')
 assert alerts.notify(ctx,fail)=='envoi_impossible'
 assert ctx['exception'] is original

def test_slack_bad_response(monkeypatch):
 temporary_url(monkeypatch)
 class Bad(Response):status=500
 assert alerts.notify(context(),lambda *args,**kwargs:Bad())=='erreur_http'

def test_slack_invalid_destination(monkeypatch):
 monkeypatch.setenv('SLACK_WEBHOOK_URL','invalide')
 assert alerts.notify(context())=='configuration_invalide'

def test_failed_final_validation_does_not_advance(setup,tmp_path,monkeypatch):
 import orchestration
 import warehouse
 root,state=setup;make_lot(root,3);lots.select(root,state)
 results=tmp_path/'dbt/target';results.mkdir(parents=True)
 (results/'run_results.json').write_text(json.dumps({'results':[{'unique_id':'test.fixture.final','status':'pass'}]}))
 monkeypatch.setattr(orchestration,'ROOT',tmp_path)
 def fail(*args,**kwargs):raise RuntimeError('indisponible')
 monkeypatch.setattr(warehouse,'connect',fail)
 with pytest.raises(RuntimeError):orchestration.validate(3)
 assert lots.load(state)['last_validated']==2
 assert lots.load(state)['pending']['lot']==3
 row=list(csv.DictReader((tmp_path/'logs/etl_log.csv').open()))[-1]
 assert row['statut']=='error'
