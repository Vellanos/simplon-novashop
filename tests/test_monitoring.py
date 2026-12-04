"""Formules testées sur données isolées ; intégration Streamlit en lecture seule."""
from datetime import datetime,timedelta,timezone
import json
from pathlib import Path
import sys
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'dashboard'))
import monitoring as m
NOW=datetime(2026,12,4,12,tzinfo=timezone.utc)

def run(state='success',seconds=30,days=1,ident='real'):
 start=NOW-timedelta(days=days)
 return dict(run_id=ident,state=state,start=start.isoformat(),end=(start+timedelta(seconds=seconds)).isoformat())

def etl(count=100,bad=1,scope='real',**changes):
 return dict(date_traitement=(NOW-timedelta(hours=1)).isoformat(),pipeline='novashop_pipeline',etape='csv_to_oltp',lignes_traitees=str(count),lignes_rejetees=str(bad),fichier_entree='sources/lot3/clients.csv',cible='novashop_oltp.clients',statut='ok',message=json.dumps({'dag_run':scope,'doublons':10}),**changes)

def backup(kind='full',hours=1,status='ok'):
 return {'type_sauvegarde':kind,'statut':status,'heure_fin':(NOW-timedelta(hours=hours)).isoformat()}

def measure(runs=None,logs=None,backs=None,state=None,days=30):return m.measure(runs,logs,backs,state,days,NOW)

def test_run_rate_and_skip():
 report=measure([run(),run('failed',ident='failure'),run('skipped',ident='skip'),run('running',ident='active')])
 assert report['metrics']['success']['value']==50
 assert report['counts']=={'success':1,'failed':1,'skipped':1,'running':1,'queued':0}

def test_exclude_demo_and_isolated():
 report=measure([run(),run('failed',ident='test__bad'),{**run('failed'),'dag_id':'novashop_error_demo'}], [etl(),etl(100,50,'isolated__bad')])
 assert report['metrics']['success']['value']==100 and report['metrics']['reject']['value']==1

def test_absence_is_not_success():
 report=measure([],[],[],{})
 assert all(kpi['value'] is None for kpi in report['metrics'].values())
 assert measure(None)['metrics']['success']['status']=='Non mesurable'

@pytest.mark.parametrize('key,value,status',[('success',99,'Conforme'),('success',98.99,'Non conforme'),('duration',300,'Conforme'),('duration',300.01,'Non conforme'),('reject',1,'Conforme'),('reject',1.01,'Non conforme'),('delay',24,'Conforme'),('delay',24.01,'Non conforme'),('full_age',168,'Conforme'),('full_age',168.1,'Non conforme'),('partial_age',24,'Conforme'),('partial_age',24.1,'Non conforme')])
def test_thresholds(key,value,status):assert m.result(key,value)['status']==status

def test_duration_max_not_sum_tasks():
 report=measure([run(seconds=100),run(seconds=301,ident='other')])
 assert report['metrics']['duration']['value']==301
 assert measure([{**run(),'end':None}])['metrics']['duration']['value'] is None

def test_rejection_deduplicates_attempts_and_excludes_duplicates():
 previous=etl(100,9);previous['date_traitement']=(NOW-timedelta(hours=2)).isoformat()
 report=measure(logs=[previous,etl(100,1)])
 assert report['metrics']['reject']['value']==1
 assert measure(logs=[etl(0,0)])['metrics']['reject']['value'] is None
 assert measure(logs=[etl(1,2)])['metrics']['reject']['value'] is None

def test_backup_age_ignores_period_and_failed_attempts():
 report=measure(backs=[backup('full',48),backup('full',1,'error'),backup('snapshots',24)],days=7)
 assert report['metrics']['full_age']['value']==48 and report['metrics']['partial_age']['status']=='Conforme'
 assert measure(backs=[backup('full',-1)])['metrics']['full_age']['value'] is None

def test_filters():
 rows=[run(days=1),run('failed',days=10,ident='old')]
 assert measure(rows,days=7)['metrics']['success']['value']==100
 assert measure(rows,days=30)['metrics']['success']['value']==50
 assert measure(rows,days=None)['metrics']['success']['value']==50

def test_new_lot_latency_and_replay_absence():
 state={'last_validated':2}
 assert measure(state=state)['metrics']['delay']['value'] is None
 state['detections']={'3':{'detected_at':(NOW-timedelta(hours=26)).isoformat(),'validated_at':(NOW-timedelta(hours=1)).isoformat()}}
 assert measure(state=state)['metrics']['delay']['value']==25
 state['detections']['3']['validated_at']=None
 assert measure(state=state)['metrics']['delay']['value']==26

def test_invalid_dates_and_files(tmp_path):
 assert m.moment('invalid') is None and m.number('NaN') is None
 path=tmp_path/'log.csv'
 assert m.read_csv(path,['statut'])[0] is None
 path.write_text('');assert m.read_csv(path,['statut'])[0] is None
 path.write_text('autre\nvaleur\n');assert m.read_csv(path,['statut'])[0] is None

def test_connection_errors_are_safe(monkeypatch):
 def fail(*args,**kwargs):raise RuntimeError('indisponible')
 monkeypatch.setattr(m.psycopg,'connect',fail)
 assert m.dwh({'postgres':{},'passfile':'absent'})==(None,'OLAP indisponible ou accès analyst non configuré')
 monkeypatch.setattr(m.urllib.request,'urlopen',fail)
 assert m.airflow_runs()[0] is None

def test_streamlit_real_sources_filters_and_refresh():
 from streamlit.testing.v1 import AppTest
 app=AppTest.from_file(str(ROOT/'dashboard/app.py')).run(timeout=45)
 assert not app.exception
 assert any(metric.label=='Réussite des pipelines' for metric in app.metric)
 for period in ['7 jours','Historique complet','30 jours']:
  app.selectbox[0].select(period).run(timeout=45)
  assert not app.exception and not app.warning
  frames=[frame.value for frame in app.dataframe]
  dwh=next(frame for frame in frames if 'Relation' in frame.columns)
  assert dict(zip(dwh['Relation'],dwh['Lignes']))=={'dim_client':595,'dim_produit':95,'dim_categorie':9,'dim_date':655,'fct_ventes':5000}
 app.button[0].click().run(timeout=45);assert not app.exception
 assert any(metric.value=='Non mesurable' and metric.label=='Délai maximal après détection' for metric in app.metric)

def test_future_detection_is_recorded_once_and_replay_not_backfilled(tmp_path):
 sys.path.insert(0,str(ROOT/'src'))
 import lots
 root=tmp_path/'sources';root.mkdir();state=tmp_path/'lots.json'
 for lot in [2,3]:
  folder=root/f'lot{lot}';folder.mkdir()
  for table in ['clients','categories','produits','ventes']:(folder/(table+'.csv')).write_text('colonne\n')
 lots.save(state,{'last_validated':2,'last_fingerprints':lots.fingerprints(root,2),'pending':None})
 lots.select(root,state,replay=2);lots.validate_complete(2,root,state)
 assert not lots.load(state).get('detections')
 lots.select(root,state);first=lots.load(state)['pending']['detected_at']
 lots.select(root,state);assert lots.load(state)['pending']['detected_at']==first
 lots.validate_complete(3,root,state)
 entry=lots.load(state)['detections']['3']
 assert entry['detected_at']==first and m.moment(entry['validated_at'])>=m.moment(first)

def test_json_message_wrong_shape():
 row=etl();row['message']='[]'
 assert measure(logs=[row])['metrics']['reject']['status']=='Non mesurable'

def test_fractional_counters_are_invalid():
 assert measure(logs=[etl(1.5,0)])['metrics']['reject']['value'] is None

def test_malformed_state(tmp_path):
 path=tmp_path/'state.json';path.write_text('[]')
 assert m.json_file(path)[0] is None
 assert measure(state={'detections':['invalid']})['metrics']['delay']['status']=='Non mesurable'
