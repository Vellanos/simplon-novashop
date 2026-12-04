"""Sauvegardes custom, contrôle d'archives et restauration uniquement en bases temporaires."""
import argparse
import csv
from datetime import datetime,timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import uuid
from zoneinfo import ZoneInfo
import psycopg
from psycopg import sql
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from database_roles import credentials,connect as admin_connect
PRIVATE=ROOT/'.local/backups'
PGPASS=PRIVATE/'.pgpass'
LOG=ROOT/'logs/backup_log.csv'
FIELDS=['date_traitement','type_sauvegarde','base','schema','fichier','heure_debut','heure_fin','duree_s','taille_octets','statut','message']
MAGIC='simplon-novashop.backup.v1'

def now():return datetime.now(timezone.utc)

def pgpass_line(host,port,database,user,value):
 def escape(part):
  part=str(part)
  if '\n' in part or '\r' in part:raise ValueError('Champ pgpass multiligne interdit')
  return part.replace('\\','\\\\').replace(':','\\:')
 return ':'.join(escape(part) for part in [host,port,database,user,value])+'\n'

def write_private(path,content):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
 fd,name=tempfile.mkstemp(dir=path.parent)
 try:
  with os.fdopen(fd,'w') as stream:stream.write(content);stream.flush();os.fsync(stream.fileno())
  os.replace(name,path);path.chmod(0o600)
 finally:
  if Path(name).exists():Path(name).unlink()

def setup():
 os.umask(0o077);values=credentials()
 with admin_connect('postgres') as conn:exists=bool(conn.execute("SELECT 1 FROM pg_roles WHERE rolname='novashop_backup'").fetchone())
 if exists and not values.get('BACKUP_PASSWORD'):raise RuntimeError('Secret local manquant pour le compte existant')
 if not values.get('BACKUP_PASSWORD'):
  value=secrets.token_urlsafe(32);lines=(ROOT/'.env').read_text().splitlines();lines=[l for l in lines if not l.startswith('BACKUP_PASSWORD=')];lines.append('BACKUP_PASSWORD='+value)
  write_private(ROOT/'.env','\n'.join(lines)+'\n');values=credentials()
 with admin_connect('postgres') as conn:
  conn.execute((ROOT/'sql/09_backup_permissions.sql').read_text())
  if not exists:conn.execute(sql.SQL('ALTER ROLE novashop_backup PASSWORD {}').format(sql.Literal(values['BACKUP_PASSWORD'])))
 with admin_connect('novashop_olap') as conn:conn.execute((ROOT/'sql/10_backup_olap_permissions.sql').read_text())
 write_private(PGPASS,pgpass_line('127.0.0.1',values['POSTGRES_PORT'],'novashop_olap','novashop_backup',values['BACKUP_PASSWORD']))
 print('Compte de lecture OLAP et pgpass configurés ; aucune valeur affichée')

def native_env(pgpass=PGPASS):
 env={'HOME':str(Path.home()),'PGPASSFILE':str(pgpass),'PGCONNECT_TIMEOUT':'5','PATH':'/usr/bin:/bin','LC_ALL':'C.UTF-8'}
 return env

def native(args,pgpass=PGPASS):
 result=subprocess.run(args,env=native_env(pgpass),capture_output=True)
 if result.returncode:raise RuntimeError('Échec outil PostgreSQL : '+Path(args[0]).name)
 return result.stdout

def log(kind,start,status,path=None,size=0,message=None,log_path=LOG):
 end=now();log_path=Path(log_path);log_path.parent.mkdir(parents=True,exist_ok=True)
 relative=str(Path(path).relative_to(ROOT)) if path and Path(path).is_relative_to(ROOT) else Path(path).name if path else ''
 with log_path.open('a+',newline='',encoding='utf-8') as stream:
  fcntl.flock(stream,fcntl.LOCK_EX);stream.seek(0,2);writer=csv.writer(stream)
  if stream.tell()==0:writer.writerow(FIELDS)
  writer.writerow([end.isoformat(),kind,'novashop_olap','snapshots' if kind=='snapshots' else '*',relative,start.isoformat(),end.isoformat(),round((end-start).total_seconds(),6),size,status,json.dumps(message or {},ensure_ascii=False)])

def fingerprint(conn,schemas=None):
 schemas=schemas or ['public','staging','snapshots','marts']
 relations=conn.execute("SELECT table_schema,table_name FROM information_schema.tables WHERE table_schema=ANY(%s) AND table_type='BASE TABLE' ORDER BY 1,2",(schemas,)).fetchall()
 result={}
 for schema,table in relations:
  rows=conn.execute(sql.SQL('SELECT * FROM {}').format(sql.Identifier(schema,table))).fetchall()
  canonical=sorted(json.dumps(row,default=str,ensure_ascii=False) for row in rows)
  columns=conn.execute("SELECT column_name,data_type,is_nullable,numeric_precision,numeric_scale FROM information_schema.columns WHERE table_schema=%s AND table_name=%s ORDER BY ordinal_position",(schema,table)).fetchall()
  result[schema+'.'+table]={'rows':len(rows),'sha256':hashlib.sha256('\n'.join(canonical).encode()).hexdigest(),'columns':columns}
 return result

def retention(directory,kind,keep):
 directory=Path(directory).resolve();pattern=re.compile(r'novashop_olap_'+kind+r'_[0-9]{8}_[0-9]{6}\.dump')
 managed=[]
 for path in directory.iterdir():
  if not pattern.fullmatch(path.name) or path.is_symlink() or not path.is_file():continue
  meta=path.with_suffix('.json');checksum=path.with_suffix('.sha256')
  if not meta.is_file() or not checksum.is_file() or meta.is_symlink() or checksum.is_symlink():continue
  try:info=json.loads(meta.read_text())
  except (ValueError,OSError):continue
  if info.get('application')==MAGIC and info.get('status')=='ok' and info.get('file')==path.name and info.get('kind')==kind:
   digest=hashlib.sha256(path.read_bytes()).hexdigest()
   if digest==info.get('sha256') and checksum.read_text().split()[0]==digest:managed.append(path)
 for path in sorted(managed,reverse=True)[keep:]:
  assert path.resolve().parent==directory
  for entry in [path,path.with_suffix('.json'),path.with_suffix('.sha256')]:entry.unlink()

def backup(kind,*,root=None,log_path=LOG,database='novashop_olap'):
 if kind not in ('full','snapshots'):raise ValueError('Type de sauvegarde invalide')
 start=now();temporary=None;final=None;os.umask(0o077)
 root=Path(root or ROOT/'backups');directory=root/('full' if kind=='full' else 'partial');directory.mkdir(parents=True,exist_ok=True)
 PRIVATE.mkdir(parents=True,exist_ok=True,mode=0o700)
 try:
  with (PRIVATE/'backup.lock').open('a') as lock:
   fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
   stamp=datetime.now(ZoneInfo('Europe/Paris')).strftime('%Y%m%d_%H%M%S')
   final=directory/f'novashop_olap_{kind}_{stamp}.dump'
   if any(p.exists() for p in [final,final.with_suffix('.json'),final.with_suffix('.sha256')]):raise RuntimeError('Nom déjà présent ; aucun écrasement')
   fd,name=tempfile.mkstemp(prefix='.incomplete-',suffix='.dump',dir=directory);os.close(fd);temporary=Path(name)
   values=credentials()
   # Le snapshot exporté fige aussi les empreintes servant à vérifier la restauration.
   with psycopg.connect(host='127.0.0.1',port=values['POSTGRES_PORT'],dbname=database,user='novashop_backup',passfile=str(PGPASS)) as conn:
    conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
    snapshot=conn.execute('SELECT pg_export_snapshot()').fetchone()[0]
    proof=fingerprint(conn,['snapshots'] if kind=='snapshots' else None)
    args=['/usr/bin/pg_dump','--no-password','-h','127.0.0.1','-p',values['POSTGRES_PORT'],'-U','novashop_backup','-d',database,'--format=custom','--snapshot='+snapshot,'--file='+str(temporary)]
    if kind=='snapshots':args.append('--schema=snapshots')
    native(args)
   native(['/usr/bin/pg_restore','--list',str(temporary)])
   digest=hashlib.sha256(temporary.read_bytes()).hexdigest();size=temporary.stat().st_size
   info={'application':MAGIC,'status':'ok','kind':kind,'file':final.name,'sha256':digest,'size':size,'created_at':now().isoformat(),'relations':proof}
   # Le dump n'est publié comme valide qu'après écriture de ses contrôles.
   write_private(final.with_suffix('.sha256'),digest+'  '+final.name+'\n')
   write_private(final.with_suffix('.json'),json.dumps(info,default=str,ensure_ascii=False,indent=2)+'\n')
   os.replace(temporary,final);temporary=None
   retention(directory,kind,4 if kind=='full' else 7)
   log(kind,start,'ok',final,size,{'sha256':digest},log_path)
   print('Sauvegarde '+kind+' réussie : '+final.name+' ; '+str(size)+' octets')
   return final
 except Exception as exc:
  if temporary is not None:temporary.unlink(missing_ok=True)
  if final is not None and not final.exists():
   final.with_suffix('.sha256').unlink(missing_ok=True);final.with_suffix('.json').unlink(missing_ok=True)
  log(kind,start,'error',message={'erreur':type(exc).__name__},log_path=log_path)
  raise RuntimeError('Sauvegarde en échec ; aucun dump incomplet publié') from None

def validate_archive(path):
 path=Path(path)
 digest=hashlib.sha256(path.read_bytes()).hexdigest();info=json.loads(path.with_suffix('.json').read_text())
 if digest!=info['sha256'] or path.with_suffix('.sha256').read_text().split()[0]!=digest:raise ValueError('Empreinte invalide')
 native(['/usr/bin/pg_restore','--list',str(path)])
 return info

def restore_test(path):
 path=Path(path).resolve();info=validate_archive(path)
 name='novashop_restore_'+uuid.uuid4().hex[:16];created=False;values=credentials()
 try:
  with admin_connect('postgres',autocommit=True) as conn:
   conn.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(name)));created=True
  with tempfile.TemporaryDirectory(dir=PRIVATE) as directory:
   passfile=Path(directory)/'.pgpass'
   write_private(passfile,pgpass_line('127.0.0.1',values['POSTGRES_PORT'],name,values['POSTGRES_USER'],values['POSTGRES_PASSWORD']))
   native(['/usr/bin/pg_restore','--no-password','-h','127.0.0.1','-p',values['POSTGRES_PORT'],'-U',values['POSTGRES_USER'],'-d',name,'--exit-on-error','--single-transaction','--no-owner','--no-acl',str(path)],passfile)
  with admin_connect(name) as conn:
   actual=fingerprint(conn,['snapshots'] if info['kind']=='snapshots' else None)
   assert json.loads(json.dumps(actual,default=str))==info['relations'],'Données ou types restaurés différents'
   if info['kind']=='full':
    assert {'staging','snapshots','marts'} <= {name.split('.')[0] for name in actual}
   for entity in ['clients','produits']:
    expected=info['relations']['snapshots.snap_'+entity]['rows']
    assert conn.execute('SELECT count(*) FROM snapshots.snap_'+entity).fetchone()[0]==expected
  result={'archive':path.name,'kind':info['kind'],'restauration':'ok','relations':{k:v['rows'] for k,v in actual.items()},'egalite_integrale':True,'base_temporaire_supprimee':False}
 finally:
  if created:
   with admin_connect('postgres',autocommit=True) as conn:conn.execute(sql.SQL('DROP DATABASE {}').format(sql.Identifier(name)))
 if created:result['base_temporaire_supprimee']=True
 return result

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('command',choices=['setup','full','snapshots','restore-test']);parser.add_argument('archive',nargs='?');args=parser.parse_args()
 try:
  if args.command=='setup':setup()
  elif args.command=='restore-test':print(json.dumps(restore_test(args.archive),ensure_ascii=False))
  else:backup(args.command)
 except Exception:
  print('Commande de sauvegarde/restauration en échec ; aucun détail sensible affiché.');raise SystemExit(1)
