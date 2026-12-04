"""Démarrage et arrêt ciblés du seul serveur Streamlit NovaShop."""
import argparse
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import time
ROOT=Path(__file__).resolve().parents[1]
STATE=ROOT/'.local/monitoring/server.json'
APP=ROOT/'dashboard/app.py'

def owned(pid):
 try:return str(APP).encode() in Path(f'/proc/{pid}/cmdline').read_bytes().split(b'\0') and os.getpgid(pid)==pid
 except OSError:return False

def start(port):
 if STATE.exists() and owned(json.loads(STATE.read_text())['pid']):print('Dashboard déjà actif');return
 with socket.socket() as test:test.bind(('127.0.0.1',port))
 if not (ROOT/'.local/monitoring/config.json').is_file():raise RuntimeError('Exécuter monitoring-setup avant démarrage')
 with (ROOT/'logs/dashboard.log').open('ab') as log:
  process=subprocess.Popen([str(ROOT/'.venv/bin/python'),'-m','streamlit','run',str(APP),'--server.address=127.0.0.1','--server.port='+str(port),'--server.headless=true','--browser.gatherUsageStats=false'],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,start_new_session=True)
 STATE.write_text(json.dumps({'pid':process.pid,'port':port}));STATE.chmod(0o600)
 print('Dashboard démarré sur http://127.0.0.1:'+str(port))

def stop():
 if STATE.exists():
  state=json.loads(STATE.read_text());pid=state['pid']
  if owned(pid):
   os.killpg(pid,signal.SIGTERM)
   for _ in range(30):
    if not owned(pid):break
    time.sleep(.2)
   if owned(pid):raise RuntimeError('Arrêt à vérifier')
  STATE.unlink()
 print('Dashboard NovaShop arrêté')

if __name__=='__main__':
 os.umask(0o077)
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('command',choices=['start','stop']);parser.add_argument('--port',type=int,default=8501);args=parser.parse_args()
 try:
  if args.command=='start':start(args.port)
  else:stop()
 except Exception:
  print('Commande dashboard impossible ; configuration ou port local à vérifier.');raise SystemExit(1)
