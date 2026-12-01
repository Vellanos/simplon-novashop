"""Preuves ciblées avant/après chargement ; aucune modification des bases."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import warehouse as w
ROOT=w.ROOT
PROOFS=ROOT/'.local/history_validation'
RELATIONS={'staging':['clients','categories','produits','ventes'],'snapshots':['snap_clients','snap_produits'],'marts':['dim_client','dim_produit','dim_categorie','dim_date','fct_ventes']}
FIELDS={'clients':'nom,prenom,email,telephone,adresse,ville,code_postal,date_naissance','produits':'libelle,categorie_id,prix'}

def query(conn,statement,parameters=None):
 cursor=conn.execute(statement,parameters)
 return [dict(zip([c.name for c in cursor.description],row)) for row in cursor.fetchall()]

def capture(label):
 PROOFS.mkdir(parents=True,exist_ok=True)
 path=PROOFS/(label+'.json')
 if path.exists():raise RuntimeError('Preuve déjà présente : ne pas écraser')
 result={'date_capture':w.now(),'volumes':{},'snapshots':{},'examples':{}}
 analysis=json.loads((ROOT/'docs/analyse_sources.json').read_text())['comparaison']
 ids={'client_adresse':int(analysis['clients']['modifications_par_champ']['adresse'][0]),'client_nom':int(analysis['clients']['modifications_par_champ']['nom'][0]),'produit_categorie':int(analysis['produits']['modifications_par_champ']['categorie_id'][0]),'categorie_libelle':int(analysis['categories']['modifications_par_champ']['libelle'][0])}
 with w.connect('novashop_oltp') as conn:
  for table in w.COLUMNS:
   result['volumes']['oltp.'+table]=conn.execute('SELECT count(*) FROM '+table).fetchone()[0]
   rows=query(conn,'SELECT * FROM '+table+' ORDER BY 1')
   result.setdefault('empreintes_oltp',{})[table]=hashlib.sha256(json.dumps(rows,default=str).encode()).hexdigest()
 with w.connect('novashop_olap','novashop_dbt') as conn:
  for schema,tables in RELATIONS.items():
   for table in tables:
    rows=query(conn,'SELECT * FROM '+schema+'.'+table+' ORDER BY 1')
    result['volumes'][schema+'.'+table]=len(rows)
    result.setdefault('empreintes_olap',{})[schema+'.'+table]=hashlib.sha256(json.dumps(rows,default=str).encode()).hexdigest()
  for entity,columns in FIELDS.items():
   pk='client_id' if entity=='clients' else 'produit_id'
   result['snapshots'][entity]=query(conn,f'SELECT {pk},dbt_scd_id,dbt_valid_from,dbt_valid_to,md5(row({columns})::text) as metier FROM snapshots.snap_{entity} ORDER BY {pk},dbt_valid_from,dbt_scd_id')
  for name,id in ids.items():
   if name.startswith('client'):statement='SELECT client_id,client_sk,nom,prenom,adresse,ville,code_postal,date_debut_validite,date_fin_validite,est_courant FROM marts.dim_client WHERE client_id=%s ORDER BY date_debut_validite'
   elif name.startswith('produit'):statement='SELECT produit_id,produit_sk,libelle,categorie_id,prix,date_debut_validite,date_fin_validite,est_courant FROM marts.dim_produit WHERE produit_id=%s ORDER BY date_debut_validite'
   else:statement='SELECT * FROM marts.dim_categorie WHERE categorie_id=%s'
   result['examples'][name]=query(conn,statement,(id,))
  result['categories']=query(conn,'SELECT * FROM marts.dim_categorie ORDER BY categorie_id')
  result['versions']={entity:query(conn,f'SELECT count(*) filter (where dbt_valid_to is null) as courantes,count(*) filter (where dbt_valid_to is not null) as historiques FROM snapshots.snap_{entity}')[0] for entity in FIELDS}
  result['controle_faits']=query(conn,"SELECT count(*) as lignes,count(distinct vente_id) as ids_uniques,sum(montant) as somme FROM marts.fct_ventes")[0]
  result['calendrier']=query(conn,'SELECT min(date_complete) as debut,max(date_complete) as fin,count(*) as jours FROM marts.dim_date')[0]
  result['orphelins']=conn.execute('SELECT count(*) FROM marts.fct_ventes f LEFT JOIN marts.dim_client c USING(client_sk) LEFT JOIN marts.dim_produit p USING(produit_sk) LEFT JOIN marts.dim_date d USING(date_id) WHERE c.client_sk IS NULL OR p.produit_sk IS NULL OR d.date_id IS NULL').fetchone()[0]
  facts=query(conn,'SELECT f.vente_id,c.client_id,p.produit_id,f.quantite,f.montant,d.date_complete,c.est_courant as client_courant,p.est_courant as produit_courant FROM marts.fct_ventes f JOIN marts.dim_client c USING(client_sk) JOIN marts.dim_produit p USING(produit_sk) JOIN marts.dim_date d USING(date_id) ORDER BY vente_id')
 with w.connect('novashop_oltp') as conn:
  sales=query(conn,'SELECT vente_id,client_id,produit_id,quantite,montant,date_vente FROM ventes ORDER BY vente_id')
  result['somme_oltp']=conn.execute('SELECT sum(montant) FROM ventes').fetchone()[0]
 assert len(facts)==len(sales)
 for actual,origin in zip(facts,sales):
  assert (actual['vente_id'],actual['client_id'],actual['produit_id'],actual['quantite'],actual['montant'],actual['date_complete'])==tuple(origin.values())
  assert actual['client_courant'] and actual['produit_courant']
 result['faits_identiques_oltp']=True
 path.write_text(json.dumps(result,default=str,ensure_ascii=False,indent=2)+'\n')
 print(label,'preuves conservées ; volumes',result['volumes'])
 return result

def compare():
 before=json.loads((PROOFS/'lot1.json').read_text());after=json.loads((PROOFS/'lot2.json').read_text());replay=json.loads((PROOFS/'relance.json').read_text())
 assert after['volumes']==replay['volumes'] and after['empreintes_oltp']==replay['empreintes_oltp'] and after['empreintes_olap']==replay['empreintes_olap']
 summary={}
 for entity in FIELDS:
  pk='client_id' if entity=='clients' else 'produit_id'
  old={r['dbt_scd_id']:r for r in before['snapshots'][entity]};new={r['dbt_scd_id']:r for r in after['snapshots'][entity]}
  assert set(old)<=set(new)
  for key,row in old.items():
   assert all(row[field]==new[key][field] for field in [pk,'dbt_valid_from','metier'])
  current={r[pk]:r for r in new.values() if r['dbt_valid_to'] is None}
  assert len(current)==after['versions'][entity]['courantes']
  changed=[key for key,row in old.items() if new[key]['dbt_valid_to'] is not None]
  for key in changed:
   replacement=current[old[key][pk]]
   assert replacement['dbt_scd_id']!=key and replacement['metier']!=old[key]['metier']
   assert new[key]['dbt_valid_to']==replacement['dbt_valid_from']
  summary[entity]={'anciennes_cles_conservees':len(old),'versions_fermees':len(changed),'nouveaux_identifiants':len(set(current)-{r[pk] for r in old.values()}),'versions_purement_techniques':0}
 for entity,expected in [('clients',595),('produits',95)]:assert after['volumes']['snapshots.snap_'+entity]==expected
 assert after['versions']=={'clients':{'courantes':550,'historiques':45},'produits':{'courantes':85,'historiques':10}}
 assert after['controle_faits']['ids_uniques']==5000 and after['orphelins']==0 and after['somme_oltp']==after['controle_faits']['somme']
 assert after['calendrier']=={'debut':'2024-01-15','fin':'2025-10-30','jours':655}
 with w.connect('novashop_olap','novashop_dbt') as conn:
  for entity,columns in FIELDS.items():
   dimension='dim_client' if entity=='clients' else 'dim_produit'
   key='client_sk' if entity=='clients' else 'produit_sk'
   business_d=','.join('d.'+c for c in columns.split(','));business_s=','.join('s.'+c for c in columns.split(','))
   assert conn.execute(f"SELECT count(*) FROM marts.{dimension} d FULL JOIN snapshots.snap_{entity} s ON d.{key}=s.dbt_scd_id WHERE d.{key} IS NULL OR s.dbt_scd_id IS NULL OR row(d.date_debut_validite,d.date_fin_validite,d.est_courant,md5(row({business_d})::text)) IS DISTINCT FROM row(s.dbt_valid_from,s.dbt_valid_to,s.dbt_valid_to IS NULL,md5(row({business_s})::text))").fetchone()[0]==0
  changes=conn.execute("SELECT count(*) filter (where row(old.adresse,old.ville,old.code_postal) IS DISTINCT FROM row(new.adresse,new.ville,new.code_postal)),count(*) filter (where row(old.nom,old.prenom) IS DISTINCT FROM row(new.nom,new.prenom)) FROM snapshots.snap_clients old JOIN snapshots.snap_clients new ON old.client_id=new.client_id AND old.dbt_valid_to=new.dbt_valid_from").fetchone()
  assert changes==(40,5)
  assert conn.execute("SELECT count(*) FROM snapshots.snap_produits old JOIN snapshots.snap_produits new ON old.produit_id=new.produit_id AND old.dbt_valid_to=new.dbt_valid_from WHERE old.categorie_id<>new.categorie_id").fetchone()[0]==10
 old_categories={r['categorie_id']:r['libelle'] for r in before['categories']};new_categories={r['categorie_id']:r['libelle'] for r in after['categories']}
 assert len(new_categories.keys()-old_categories.keys())==1
 assert sum(old_categories[k]!=new_categories[k] for k in old_categories)==1
 summary['metier']={'demenagements':changes[0],'corrections_noms':changes[1],'recategorisations':10,'nouvelle_categorie':1,'categorie_renommee':1}
 (PROOFS/'comparaison.json').write_text(json.dumps(summary,indent=2))
 print('Historique et relance vérifiés :',summary,'; somme exacte',after['somme_oltp'])
 return before,after,replay,summary

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('phase',choices=['lot1','lot2','relance','compare']);args=parser.parse_args()
 if args.phase=='compare':compare()
 else:capture(args.phase)
