"""Régression de première installation : comptes Airflow préparés avant démarrage."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from monitoring_setup import prepare_accounts

def test_first_install_and_existing_accounts_preserved(tmp_path):
 path=tmp_path/'private/accounts.json'
 first=prepare_accounts(path)
 assert set(first)=={'admin','nova_monitor'}
 assert all(len(value)>=32 for value in first.values())
 assert path.stat().st_mode & 0o777==0o600
 assert prepare_accounts(path)==first
 assert path.parent.stat().st_mode & 0o777==0o700
