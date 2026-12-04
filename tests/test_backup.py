"""Rétention et crontab isolées ; le test pg_dump n'écrit que dans un dossier temporaire."""
import csv
import fcntl
import hashlib
import json
from pathlib import Path
import secrets
import sys
import subprocess
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import backup as b
import backup_cron as cron


def test_pgpass_escape_and_permissions(tmp_path):
 value=secrets.token_urlsafe(16)+':'+chr(92)
 line=b.pgpass_line('127.0.0.1',5433,'base','role',value)
 assert line.endswith(value.replace(chr(92),chr(92)*2).replace(':',chr(92)+':')+'\n')
 path=tmp_path/'.pgpass';b.write_private(path,line)
 assert path.stat().st_mode & 0o777==0o600
 with pytest.raises(ValueError):b.pgpass_line('host',5433,'base','role',value+'\n')


def test_native_environment_is_minimal(monkeypatch):
 monkeypatch.setenv('PGPASSWORD',secrets.token_urlsafe(16))
 env=b.native_env()
 assert 'PGPASSWORD' not in env and 'POSTGRES_PASSWORD' not in env
 assert env['PGPASSFILE']==str(b.PGPASS)


@pytest.mark.parametrize('kind,keep',[('full',4),('snapshots',7)])
def test_retention_strict_and_isolated(tmp_path,kind,keep):
 for index in range(1,11):
  path=tmp_path/f'novashop_olap_{kind}_202601{index:02d}_030000.dump';path.write_bytes(bytes([index]))
  digest=hashlib.sha256(path.read_bytes()).hexdigest()
  path.with_suffix('.json').write_text(json.dumps({'application':b.MAGIC,'status':'ok','kind':kind,'file':path.name,'sha256':digest}))
  path.with_suffix('.sha256').write_text(digest+'  '+path.name+'\n')
 unrelated=tmp_path/'autre_projet.dump';unrelated.write_bytes(b'conserver')
 unmanaged=tmp_path/f'novashop_olap_{kind}_20250101_030000.dump';unmanaged.write_bytes(b'non gere')
 b.retention(tmp_path,kind,keep)
 assert len(list(tmp_path.glob('*.json')))==keep
 assert unrelated.exists() and unmanaged.exists()
 assert sorted(p.name for p in tmp_path.glob('*.json'))[0].endswith(f'202601{11-keep:02d}_030000.json')


def test_cron_preserves_other_entries_and_is_idempotent():
 original='MAILTO=""\n17 5 * * * /usr/bin/true\n'
 installed=cron.merge(original,True)
 assert installed.startswith(original)
 assert cron.merge(installed,True)==installed
 assert cron.merge(installed,False)==original
 assert installed.count('0 2 * * 0 ')==1 and installed.count('0 3 * * * ')==1
 with pytest.raises(ValueError):cron.merge(cron.BEGIN+'\n',True)


def test_invalid_archive_refused(tmp_path):
 path=tmp_path/'invalid.dump';path.write_bytes(b'archive invalide')
 digest=hashlib.sha256(path.read_bytes()).hexdigest()
 path.with_suffix('.json').write_text(json.dumps({'sha256':digest}))
 path.with_suffix('.sha256').write_text(digest+'  '+path.name)
 with pytest.raises(RuntimeError):b.validate_archive(path)
 assert subprocess.run([str(ROOT/'.venv/bin/python'),str(ROOT/'scripts/backup.py'),'restore-test',str(path)],capture_output=True).returncode!=0


def test_checksum_mismatch(tmp_path):
 path=tmp_path/'invalid.dump';path.write_bytes(b'archive invalide')
 path.with_suffix('.json').write_text(json.dumps({'sha256':'different'}));path.with_suffix('.sha256').write_text('different')
 with pytest.raises(ValueError):b.validate_archive(path)


def test_real_dump_failure_is_logged_and_incomplete_removed(tmp_path,monkeypatch):
 original=b.native
 def controlled(args,*rest,**kwargs):
  if Path(args[0]).name=='pg_dump':args=[*args,'--novashop-controlled-failure']
  return original(args,*rest,**kwargs)
 monkeypatch.setattr(b,'native',controlled)
 log=tmp_path/'backup_log.csv'
 with pytest.raises(RuntimeError):b.backup('snapshots',root=tmp_path/'backups',log_path=log)
 assert not list((tmp_path/'backups/partial').iterdir())
 rows=list(csv.DictReader(log.open()))
 assert list(rows[0])==b.FIELDS and rows[-1]['statut']=='error'


def test_concurrent_backups_rejected(tmp_path):
 b.PRIVATE.mkdir(parents=True,exist_ok=True)
 with (b.PRIVATE/'backup.lock').open('a') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  with pytest.raises(RuntimeError):b.backup('full',root=tmp_path/'backups',log_path=tmp_path/'log.csv')
 assert list(csv.DictReader((tmp_path/'log.csv').open()))[-1]['statut']=='error'
