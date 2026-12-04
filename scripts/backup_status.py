"""Indicateurs textuels du journal de sauvegarde, sans dashboard."""
import csv
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
path=ROOT/'logs/backup_log.csv'
rows=list(csv.DictReader(path.open())) if path.exists() else []
for kind in ['full','snapshots']:
 selected=[r for r in rows if r['type_sauvegarde']==kind];success=[r for r in selected if r['statut']=='ok']
 print(kind,':',len(success),'réussites /',len(selected),'tentatives ; taux',f'{100*len(success)/len(selected):.1f}%' if selected else 'sans exécution')
 if success:
  latest=success[-1];print('Dernier succès :',latest['date_traitement'],'; durée',latest['duree_s'],'s ; taille',latest['taille_octets'],'octets')
for directory in ['full','partial']:
 for path in sorted((ROOT/'backups'/directory).glob('*.dump')):print(path.relative_to(ROOT),path.stat().st_size,'octets')
