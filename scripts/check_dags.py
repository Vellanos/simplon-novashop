"""Contrôles structurels avec l'environnement Airflow existant."""
from pathlib import Path
from airflow.dag_processing.dagbag import DagBag
ROOT=Path(__file__).resolve().parents[1]
bag=DagBag(dag_folder=ROOT/'airflow/dags')
assert not bag.import_errors, 'Erreur import DAG'
dag=bag.get_dag('novashop_pipeline');demo=bag.get_dag('novashop_error_demo')
expected=['detect_lot','csv_to_oltp','oltp_to_staging','dbt_snapshots','dbt_models','dbt_tests','validate_lot']
assert set(dag.task_ids)==set(expected)
assert dag.max_active_runs==1 and not dag.catchup
assert str(dag.timezone)=='Europe/Paris'
assert dag.timetable.expression=='0 8 * * *'
for first,second in zip(expected,expected[1:]):assert second in dag.get_task(first).downstream_task_ids
for task in dag.tasks:
 assert task.retries==1 and task.retry_delay.total_seconds()==30 and task.on_failure_callback
assert demo.get_task('controlled_failure').retries==0
print('DAG valides : dépendances, 8 h Europe/Paris, catchup désactivé, concurrence et retries vérifiés')
