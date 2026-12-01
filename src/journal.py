"""Journal CSV commun aux chaînes de données."""
import csv
import json
from datetime import datetime, timezone

LOG_COLUMNS=['date_traitement','pipeline','etape','fichier_entree','cible','heure_debut','heure_fin','duree_s','lignes_traitees','lignes_rejetees','statut','message']


def now():return datetime.now(timezone.utc)

def log_entry(path,table,lot,start,status,count,rejected,message,database,*,pipeline="novashop_csv_oltp",source=None,target=None,step=None,end_time=None):
 end=end_time or now();path.parent.mkdir(parents=True,exist_ok=True)
 record=[end.isoformat(),pipeline,step or 'load_'+table,source or f'sources/lot{lot}/{table}.csv',target or database+'.'+table,start.isoformat(),end.isoformat(),round((end-start).total_seconds(),6),count,rejected,status,json.dumps(message,ensure_ascii=False)]
 exists=path.exists() and path.stat().st_size>0
 with path.open('a',encoding='utf-8',newline='') as stream:
  writer=csv.writer(stream)
  if not exists:writer.writerow(LOG_COLUMNS)
  writer.writerow(record)
