"""Gestion exclusive du bloc cron NovaShop ; aucune modification des autres tâches."""
import argparse
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import shlex
import subprocess
import time
import uuid
ROOT=Path(__file__).resolve().parents[1]
BEGIN='# BEGIN simplon-novashop backups'
END='# END simplon-novashop backups'
ENV={**os.environ,'LC_ALL':'C','PATH':'/usr/bin:/bin'}

def read():
 result=subprocess.run(['/usr/bin/crontab','-l'],env=ENV,capture_output=True,text=True)
 if result.returncode==0:return result.stdout
 if result.returncode==1 and 'no crontab for' in result.stderr:return ''
 raise RuntimeError('Lecture crontab impossible')

def command(kind):
 words=['/usr/bin/env','-i','HOME='+str(Path.home()),'PATH=/usr/bin:/bin','LC_ALL=C.UTF-8','TZ=Europe/Paris',str(ROOT/'.venv/bin/python'),str(ROOT/'scripts/backup.py'),kind]
 return (' '.join(map(shlex.quote,words))+' >> '+shlex.quote(str(ROOT/'logs/backup_cron.log'))+' 2>&1').replace('%',r'\%')

def merge(original,enabled):
 lines=original.splitlines(keepends=True)
 starts=[i for i,line in enumerate(lines) if line.rstrip('\r\n')==BEGIN];ends=[i for i,line in enumerate(lines) if line.rstrip('\r\n')==END]
 if starts or ends:
  if len(starts)!=1 or len(ends)!=1 or starts[0]>=ends[0]:raise ValueError('Bloc cron ambigu ; aucune modification')
  del lines[starts[0]:ends[0]+1]
 result=''.join(lines)
 if enabled:
  if result and not result.endswith('\n'):result+='\n'
  result+='\n'.join([BEGIN,'0 2 * * 0 '+command('full'),'0 3 * * * '+command('snapshots'),END])+'\n'
 return result

def timezone_check():
 if Path('/etc/localtime').resolve()!=Path('/usr/share/zoneinfo/Europe/Paris'):raise RuntimeError('Fuseau cron non conforme ; aucune modification du système')
 values=subprocess.run(['/usr/bin/systemctl','show','cron','-p','Environment','--value'],capture_output=True,text=True,check=True).stdout
 for item in shlex.split(values):
  if item.startswith('TZ=') and item!='TZ=Europe/Paris':raise RuntimeError('Fuseau explicite de cron différent')
 subprocess.run(['/usr/bin/systemctl','is-active','--quiet','cron'],check=True)

def write(expected,new):
 if read()!=expected:raise RuntimeError('Crontab modifiée simultanément ; installation annulée')
 subprocess.run(['/usr/bin/crontab','-'],input=new,env=ENV,text=True,capture_output=True,check=True)

def install(enabled=True):
 if enabled:timezone_check()
 before=read();after=merge(before,enabled)
 if after!=before:write(before,after)
 print('Tâches NovaShop '+('installées : dimanche 02:00, quotidien 03:00 Europe/Paris' if enabled else 'retirées ; autres entrées préservées'))

def show():
 text=read();start=text.find(BEGIN)
 print(text[start:text.find(END,start)+len(END)] if start>=0 else 'Aucune tâche NovaShop installée')

def probe():
 timezone_check();private=ROOT/'.local/backups';private.mkdir(parents=True,exist_ok=True)
 ident=uuid.uuid4().hex;receipt=private/('cron_probe_'+ident+'.ok');marker='# simplon-novashop-probe-'+ident
 line='* * * * * '+command('snapshots')+' && /usr/bin/touch '+shlex.quote(str(receipt))+' '+marker+'\n'
 before=read();write(before,before+('' if not before or before.endswith('\n') else '\n')+line)
 start=datetime.now(timezone.utc).isoformat();success=False
 try:
  deadline=time.monotonic()+145
  while time.monotonic()<deadline:
   if receipt.exists():success=True;break
   time.sleep(2)
  if not success:raise RuntimeError('Aucune preuve d’exécution cron reçue dans le délai')
  result={'execution_cron_confirmee':True,'installation':start,'constat':datetime.now(timezone.utc).isoformat(),'marqueur_temporaire_retire':True}
  (private/'cron_probe_report.json').write_text(json.dumps(result,indent=2))
  print('Exécution réelle par cron confirmée ; entrée temporaire retirée')
 finally:
  current=read();clean=''.join(l for l in current.splitlines(keepends=True) if not l.rstrip().endswith(marker))
  if clean!=current:write(current,clean)
  receipt.unlink(missing_ok=True)

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('command',choices=['install','remove','show','probe']);args=parser.parse_args()
 try:
  if args.command=='install':install()
  elif args.command=='remove':install(False)
  elif args.command=='show':show()
  else:probe()
 except Exception:
  print('Gestion cron en échec ; aucun contenu étranger ou sensible affiché.');raise SystemExit(1)
