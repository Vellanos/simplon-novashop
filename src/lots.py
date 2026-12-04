"""Suivi local atomique des lots ; aucun accès aux bases dans la sélection."""
from contextlib import contextmanager
import fcntl
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

ROOT=Path(__file__).resolve().parents[1]
class LotError(ValueError):
 pass

STATE=ROOT/'.local/orchestration/lots.json'

@contextmanager
def locked(path=STATE):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
 with path.with_suffix('.lock').open('a') as lock:
  os.chmod(lock.name,0o600);fcntl.flock(lock,fcntl.LOCK_EX)
  yield path

def load(path=STATE):
 if not Path(path).exists():raise RuntimeError('Suivi des lots non initialisé')
 return json.loads(Path(path).read_text())

def save(path,state):
 fd,name=tempfile.mkstemp(dir=Path(path).parent)
 try:
  with os.fdopen(fd,'w') as stream:json.dump(state,stream,indent=2);stream.flush();os.fsync(stream.fileno())
  os.replace(name,path)
 finally:
  if Path(name).exists():Path(name).unlink()

def fingerprints(root,lot):
 required=['clients','categories','produits']+(['ventes'] if lot>1 else [])
 result={}
 for table in required:
  path=Path(root)/f'lot{lot}'/(table+'.csv')
  if not path.is_file():raise LotError('Lot incomplet : '+table+'.csv absent')
  result[table]=hashlib.sha256(path.read_bytes()).hexdigest()
 return result

def select(root=ROOT/'sources',path=STATE,replay=None,validate=None):
 with locked(path) as path:
  state=load(path);last=state['last_validated'];pending=state.get('pending')
  if replay is not None:
   if type(replay) is not int or replay!=last:raise LotError('Seule la relance du dernier lot validé est autorisée')
   if pending and pending['lot']!=last:raise LotError('Un lot suivant est en cours de reprise')
   lot=replay
  elif pending:lot=pending['lot']
  else:
   found={int(p.name[3:]) for p in Path(root).iterdir() if p.is_dir() and re.fullmatch(r'lot[1-9][0-9]*',p.name)}
   future={n for n in found if n>last}
   if not future:return None
   lot=last+1
   if lot not in future:raise LotError('Lot intermédiaire manquant')
  if lot not in (last,last+1):raise LotError('Ordre de lots incohérent')
  hashes=fingerprints(root,lot)
  expected=pending['fingerprints'] if pending else state.get('last_fingerprints') if lot==last else None
  if expected and hashes!=expected:raise LotError('Le contenu du lot a changé depuis sa sélection ou validation')
  if validate:validate(lot)
  first=pending.get('detected_at') if pending else None
  if lot>last and not first:first=datetime.now(timezone.utc).isoformat()
  state['pending']={'lot':lot,'fingerprints':hashes,'detected_at':first}
  if first:state.setdefault('detections',{}).setdefault(str(lot),{'detected_at':first,'validated_at':None})
  save(path,state)
  return lot

def validate_complete(lot,root=ROOT/'sources',path=STATE):
 with locked(path) as path:
  state=load(path);pending=state.get('pending')
  if not pending or pending['lot']!=lot:raise LotError('Aucun lot correspondant en attente')
  if fingerprints(root,lot)!=pending['fingerprints']:raise LotError('Sources modifiées pendant le traitement')
  if pending.get('detected_at'):state.setdefault('detections',{})[str(lot)]={'detected_at':pending['detected_at'],'validated_at':datetime.now(timezone.utc).isoformat()}
  state.update(last_validated=lot,last_fingerprints=pending['fingerprints'],pending=None)
  save(path,state)

def guard(lot,path=STATE):
 if Path(path).exists():
  state=load(path)
  if lot<state['last_validated']:raise LotError('Un ancien lot ne peut pas être réintroduit')
  if lot>state['last_validated']+1:raise LotError('Lot intermédiaire manquant')
