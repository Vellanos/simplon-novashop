"""Tableau de supervision locale ; aucune opération d'écriture métier."""
from datetime import datetime
from pathlib import Path
import sys
from zoneinfo import ZoneInfo
import pandas as pd
import streamlit as st
sys.path.insert(0,str(Path(__file__).resolve().parent))
from monitoring import collect

st.set_page_config(page_title='NovaShop · Supervision',page_icon='📊',layout='wide')
st.title('NovaShop · Supervision du service')
st.caption('Pipelines, qualité des chargements et protection de l’entrepôt — observations réelles, sans garantie de disponibilité continue.')
with st.sidebar:
 st.header('Observation')
 period=st.selectbox('Période',['7 jours','30 jours','Historique complet'],index=1)
 if st.button('Actualiser',use_container_width=True):st.rerun()
 st.caption('Accès en lecture seule · API Airflow viewer · PostgreSQL analyst')
 st.caption('Les âges des sauvegardes et les volumes du DWH reflètent l’état présent, indépendamment du filtre.')

days={'7 jours':7,'30 jours':30,'Historique complet':None}[period]
report=collect(days)
st.caption('Dernière actualisation : '+datetime.fromisoformat(report['refreshed']).astimezone(ZoneInfo('Europe/Paris')).strftime('%d/%m/%Y à %H:%M:%S Europe/Paris'))
for warning in report['errors']:st.warning(warning)

st.subheader('Synthèse des objectifs')
columns=st.columns(3)
for index,(key,kpi) in enumerate(report['metrics'].items()):
 with columns[index%3]:
  value='Non mesurable' if kpi['value'] is None else f"{kpi['value']:.2f} {kpi['unit']}"
  st.metric(kpi['name'],value,border=True)
  operator='≥' if key=='success' else '≤'
  st.caption(f"Objectif {operator} {kpi['slo']:g} {kpi['unit']} · {kpi['status']}")
  if kpi['reason']:st.caption(kpi['reason'])

processing,backups,warehouse=st.tabs(['Historique des traitements','Sauvegardes','État du DWH'])
with processing:
 counts=report['counts'];cols=st.columns(4)
 for col,label,key in zip(cols,['Réussis','Échoués','Ignorés','En cours'],['success','failed','skipped','running']):col.metric(label,counts[key] if not any('API Airflow' in error for error in report['errors']) else 'Indisponible')
 st.caption('Les exécutions ignorées et non terminées sont exclues du taux de réussite. Les relances réelles sont incluses ; démonstrations et tests isolés sont exclus.')
 if report['runs']:
  frame=pd.DataFrame(report['runs']).rename(columns={'run_id':'Exécution','state':'Statut','start':'Début','end':'Fin','duration':'Durée (s)'})
  st.dataframe(frame.sort_values('Début',ascending=False),hide_index=True,use_container_width=True)
  durations=frame[frame['Statut'].isin(['success','failed'])][['Début','Durée (s)']].dropna()
  if not durations.empty:st.line_chart(durations.set_index('Début'))
 else:st.info('Aucune exécution disponible pour cette période.')
 trends=pd.DataFrame(report['rejections'])
 if not trends.empty and trends['taux_rejet'].notna().any():st.line_chart(trends.dropna().set_index('date')['taux_rejet'])
 st.markdown('**Dernières erreurs techniques**')
 if report['etl_errors']:st.dataframe(pd.DataFrame(report['etl_errors']).tail(20),hide_index=True,use_container_width=True)
 else:st.caption('Aucune erreur ETL opérationnelle enregistrée sur cette période, ou journal indisponible signalé ci-dessus.')
with backups:
 for kind,label in [('full','Complète'),('snapshots','Partielle snapshots')]:
  last=report['last_backups'][kind]
  st.write(label+' — dernier succès connu : '+(datetime.fromisoformat(last).astimezone(ZoneInfo('Europe/Paris')).strftime('%d/%m/%Y %H:%M:%S') if last else 'Non mesurable'))
 if report['backups']:
  allowed=['date_traitement','type_sauvegarde','statut','duree_s','taille_octets']
  st.dataframe(pd.DataFrame([{key:row.get(key) for key in allowed} for row in report['backups']]).sort_values('date_traitement',ascending=False),hide_index=True,use_container_width=True)
 else:st.info('Aucune sauvegarde disponible pour cette période.')
with warehouse:
 if report['volumes'] is None:st.info('Volumes indisponibles : aucune valeur de remplacement n’est affichée.')
 else:
  volumes=report['volumes'];st.dataframe(pd.DataFrame([{'Relation':key,'Lignes':volumes[key]} for key in ['dim_client','dim_produit','dim_categorie','dim_date','fct_ventes']]),hide_index=True,use_container_width=True)
  st.dataframe(pd.DataFrame([{'Dimension':entity,'Courantes':volumes[entity+'_courantes'],'Historiques':volumes[entity+'_historiques']} for entity in ['client','produit']]),hide_index=True,use_container_width=True)
