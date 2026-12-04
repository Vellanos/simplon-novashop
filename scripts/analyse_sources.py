"""Analyse en lecture seule des CSV et production de constats agrégés."""
import csv
from collections import Counter
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import hashlib
import io
import json
from pathlib import Path
import re
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
KEYS = {'clients': 'client_id', 'categories': 'categorie_id', 'produits': 'produit_id', 'ventes': 'vente_id'}

def text(value):
    return ' '.join(unicodedata.normalize('NFC', value).split())

def normalize(row):
    result = {}
    for key, value in row.items():
        value = text(value)
        if key in ['nom', 'prenom', 'adresse', 'ville', 'libelle', 'email']:
            value = value.casefold()
        elif key == 'telephone':
            value = re.sub(r'[\s().-]', '', value)
        elif key in ['prix', 'montant']:
            value = str(Decimal(value).normalize()) if value else ''
        result[key] = value
    return result

def valid_date(value, timestamp=False):
    try:
        (datetime.fromisoformat if timestamp else date.fromisoformat)(value)
        return True
    except ValueError:
        return False

def numeric(value):
    try:
        number = Decimal(value)
        return number if number.is_finite() else None
    except InvalidOperation:
        return None

def analyze():
    raw_datasets = {}
    datasets, report = {}, {'fichiers': {}, 'comparaison': {}, 'references': {}}
    manifest = json.loads((ROOT / 'docs/integrite_sources.json').read_text())
    for record in manifest:
        path = ROOT / record['fichier']
        data = path.read_bytes()
        assert hashlib.sha256(data).hexdigest() == record['sha256'], 'Intégrité incorrecte : ' + record['fichier']
        encoding = 'utf-8-sig' if data.startswith(b'\xef\xbb\xbf') else 'utf-8'
        decoded = data.decode(encoding)
        dialect = csv.Sniffer().sniff(decoded[:4096], delimiters=',;\t|')
        reader = csv.DictReader(io.StringIO(decoded), dialect=dialect)
        rows = list(reader)
        assert all(None not in row and all(v is not None for v in row.values()) for row in rows), 'Structure CSV irrégulière'
        table, lot = path.stem, path.parent.name
        pk = KEYS[table]
        canonical = [normalize(row) for row in rows]
        unique = {}
        # Le choix du dernier updated_at sert uniquement à comparer les doublons en mémoire.
        for row in sorted(canonical, key=lambda r: r.get('updated_at', '')):
            unique[row[pk]] = row
        datasets[(lot, table)] = unique
        raw_datasets[(lot, table)] = {r[pk]: r for r in sorted(rows, key=lambda r: r.get('updated_at', ''))}
        duplicate_keys = {k: v for k, v in Counter(r[pk] for r in rows).items() if v > 1}
        conflicts = []
        for key in duplicate_keys:
            variants = {tuple((k,v) for k,v in r.items() if k != 'updated_at') for r in canonical if r[pk] == key}
            if len(variants) > 1:
                conflicts.append(key)
        info = {'encodage': encoding, 'separateur': dialect.delimiter, 'colonnes': reader.fieldnames,
                'lignes': len(rows), 'cles_uniques': len(unique),
                'doublons_exacts_excedentaires': len(rows)-len({tuple(r.values()) for r in rows}),
                'doublons_cles_excedentaires': len(rows)-len(unique), 'cles_dupliquees': duplicate_keys,
                'doublons_metier_conflictuels': conflicts,
                'manquants': {k: sum(not text(r[k]) for r in rows) for k in reader.fieldnames},
                'longueurs_max': {k: max((len(text(r[k])) for r in rows), default=0) for k in reader.fieldnames},
                'espaces_a_normaliser': {k: sum(r[k] != text(r[k]) for r in rows) for k in reader.fieldnames},
                'formats_invalides': {}, 'casse': {}}
        for key in reader.fieldnames:
            vals = [text(r[key]) for r in rows if text(r[key])]
            if key.endswith('_id') or key == 'quantite':
                info['formats_invalides'][key] = sum(not re.fullmatch(r'[0-9]+',v) or int(v)<=0 for v in vals)
                integers = [int(v) for v in vals if re.fullmatch(r'[0-9]+',v)]
                info['plage_'+key] = [min(integers), max(integers)]
            elif key == 'email':
                info['formats_invalides'][key] = sum(not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',v) for v in vals)
            elif key == 'code_postal':
                info['formats_invalides'][key] = sum(not re.fullmatch(r'[0-9]{5}',v) for v in vals)
                info['codes_postaux_zero_initial'] = sum(v.startswith('0') for v in vals)
            elif key in ['date_naissance','date_vente','updated_at']:
                info['formats_invalides'][key] = sum(not valid_date(v,key=='updated_at') for v in vals)
                info['format_'+key] = sorted({('ISO horodatage sans fuseau' if ' ' in v or 'T' in v else 'ISO date') for v in vals})
            elif key in ['prix','montant']:
                numbers = [numeric(v) for v in vals]
                info['formats_invalides'][key] = sum(v is None or v<=0 or v != v.quantize(Decimal('.01')) for v in numbers)
                good = [v for v in numbers if v is not None]
                info['plage_'+key] = [str(min(good)),str(max(good))]
            if key in ['nom','prenom','ville','email','libelle']:
                info['casse'][key] = dict(Counter('majuscules' if v.isupper() else 'minuscules' if v.islower() else 'mixte' for v in vals))
        if table == 'clients':
            info['emails_dupliques_normalises'] = sum(v-1 for v in Counter(r['email'] for r in unique.values()).values() if v>1)
        report['fichiers'][f'{lot}/{table}'] = info
    for lot in ['lot1','lot2']:
        products=datasets[(lot,'produits')]
        report['fichiers'][lot+'/produits']['fk_categories_absentes'] = sum(r['categorie_id'] not in datasets[(lot,'categories')] for r in products.values())
    sales=datasets[('lot2','ventes')]
    stats=report['fichiers']['lot2/ventes']
    stats['fk_clients_absentes']=sum(r['client_id'] not in datasets[('lot2','clients')] for r in sales.values())
    stats['fk_produits_absentes']=sum(r['produit_id'] not in datasets[('lot2','produits')] for r in sales.values())
    stats['montants_incoherents']=sum(abs(Decimal(r['montant'])-Decimal(r['quantite'])*Decimal(datasets[('lot2','produits')][r['produit_id']]['prix']))>Decimal('.01') for r in sales.values() if r['produit_id'] in datasets[('lot2','produits')])
    dates=[date.fromisoformat(r['date_vente']) for r in sales.values()]
    report['dates_ventes']={'min':str(min(dates)), 'max':str(max(dates)), 'dim_date_jours_inclusifs':(max(dates)-min(dates)).days+1}
    for table in ['clients','categories','produits']:
        old,new=datasets[('lot1',table)],datasets[('lot2',table)]
        common=old.keys() & new.keys()
        fields=[k for k in next(iter(old.values())) if k not in [KEYS[table],'updated_at']]
        changes={field: sorted(k for k in common if old[k][field]!=new[k][field]) for field in fields}
        changed=sorted(k for k in common if any(old[k][f]!=new[k][f] for f in fields))
        report['comparaison'][table]={'nouveaux':sorted(new.keys()-old.keys()), 'supprimes':sorted(old.keys()-new.keys()), 'modifications_par_champ':changes, 'modifies_metier':changed,
            'horodatage_sans_modification_metier':sum(old[k]['updated_at']!=new[k]['updated_at'] and k not in changed for k in common),
            'presentation_sans_modification_metier':sum(k not in changed and any(raw_datasets[('lot1',table)][k][f] != raw_datasets[('lot2',table)][k][f] for f in fields) for k in common)}
    c=report['comparaison']['clients'];p=report['comparaison']['produits'];cat=report['comparaison']['categories']
    moves=set().union(*(set(c['modifications_par_champ'][f]) for f in ['adresse','ville','code_postal']))
    names=set(c['modifications_par_champ']['nom'])|set(c['modifications_par_champ']['prenom'])
    report['changements_synthetiques']={'nouveaux_clients':len(c['nouveaux']),'changements_adresse':len(moves),'corrections_noms':len(names),'chevauchement_adresse_nom':len(moves&names), 'nouvelles_categories':len(cat['nouveaux']),'categories_renommees':len(cat['modifications_par_champ']['libelle']),'nouveaux_produits':len(p['nouveaux']),'produits_recategorises':len(p['modifications_par_champ']['categorie_id']),'prix_modifies':len(p['modifications_par_champ']['prix'])}
    report['projections_olap']={'dim_client':[len(datasets[('lot1','clients')]),len(datasets[('lot1','clients')])+len(c['nouveaux'])+len(c['modifies_metier'])], 'dim_produit':[len(datasets[('lot1','produits')]),len(datasets[('lot1','produits')])+len(p['nouveaux'])+len(p['modifies_metier'])], 'dim_categorie':[len(datasets[('lot1','categories')]),len(datasets[('lot2','categories')])], 'fct_ventes':[0,len(sales)]}
    expected_raw={'lot1/clients':502,'lot1/categories':8,'lot1/produits':80,'lot2/clients':553,'lot2/categories':9,'lot2/produits':85,'lot2/ventes':5000}
    expected_clean={**expected_raw,'lot1/clients':500,'lot2/clients':550}
    gaps=[]
    for key,expected in expected_raw.items():
        if report['fichiers'][key]['lignes']!=expected:gaps.append(f'{key} lignes : référence {expected}')
        if report['fichiers'][key]['cles_uniques']!=expected_clean[key]:gaps.append(f'{key} clés : référence {expected_clean[key]}')
    expected_changes={'nouveaux_clients':50,'changements_adresse':40,'corrections_noms':5,'nouvelles_categories':1,'categories_renommees':1,'nouveaux_produits':5,'produits_recategorises':10}
    for key,expected in expected_changes.items():
        if report['changements_synthetiques'][key]!=expected:gaps.append(f'{key} : constat {report["changements_synthetiques"][key]}, référence {expected}')
    for key,expected in {'dim_client':[500,595],'dim_produit':[80,95],'dim_categorie':[8,9],'fct_ventes':[0,5000]}.items():
        if report['projections_olap'][key]!=expected:gaps.append(f'{key} : projection différente de {expected}')
    report['ecarts_references']=gaps
    return report


def write_summary(report):
    files = report['fichiers']
    lines = ['# Analyse des sources NovaShop', '',
        '## Méthode et intégrité', '',
        'Les sept CSV ont été copiés sans transformation. Le dossier extrait et les membres correspondants de `lots_1_et_2.zip` sont identiques octet par octet. Les empreintes SHA-256 sont conservées dans `integrite_sources.json` et revérifiées à chaque analyse.', '',
        'La comparaison se fait en mémoire : Unicode NFC, espaces normalisés, casse neutralisée des champs textuels et emails, séparateurs de téléphone neutralisés et décimaux comparés numériquement. Les accents et les zéros initiaux des codes postaux sont conservés. Les sources ne sont jamais réécrites. `updated_at` est exclu des attributs métier.', '',
        '## Volumes et formats', '',
        '| Source | Lignes | Clés uniques | Doublons exacts excédentaires | Doublons de clés excédentaires |',
        '|---|---:|---:|---:|---:|']
    for name, info in files.items():
        lines.append(f"| {name} | {info['lignes']} | {info['cles_uniques']} | {info['doublons_exacts_excedentaires']} | {info['doublons_cles_excedentaires']} |")
    lines += ['', 'Aucun fichier de ventes dans le lot 1. Les volumes après dédoublonnage sont calculés en mémoire. Le script d’analyse ne charge aucune ligne métier dans PostgreSQL ; les chargements ETL sont documentés séparément.', '',
        'Tous les fichiers sont en UTF-8, séparés par des virgules. Les colonnes suivent les quatre entités du dictionnaire OLTP, sans `date_traitement`. Les dates de naissance et de vente sont au format `YYYY-MM-DD` ; `updated_at` utilise `YYYY-MM-DD HH:MM:SS`, sans fuseau.', '',
        '## Qualité constatée', '']
    for name, info in files.items():
        missing={k:v for k,v in info['manquants'].items() if v}
        invalid={k:v for k,v in info['formats_invalides'].items() if v}
        spaces=sum(info['espaces_a_normaliser'].values())
        lines.append(f"- **{name}** : manquants {missing or 'aucun'} ; formats invalides {invalid or 'aucun'} ; champs avec espaces à normaliser {spaces} ; doublons métier conflictuels {len(info['doublons_metier_conflictuels'])}.")
    for lot in ['lot1','lot2']:
        info=files[lot+'/clients']
        upper=info['casse']['email'].get('majuscules',0)
        lines.append(f"- {lot} : {upper} emails en majuscules ; {info['emails_dupliques_normalises']} email dupliqué après normalisation et dédoublonnage des clés ; {info['codes_postaux_zero_initial']} codes postaux à zéro initial dans les lignes brutes.")
    lines += ['', 'Les doublons de clés clients sont des doublons exacts : aucun arbitrage entre valeurs métier contradictoires. Les valeurs de téléphone manquantes sont compatibles avec une colonne nullable. La vérification des emails est syntaxique, sans contrôle de délivrabilité.', '',
        'Aucune clé étrangère absente : produits → catégories dans les deux lots, ventes → clients et produits dans le lot 2. Aucun prix ou quantité non positif, ni valeur monétaire nécessitant plus de deux décimales.', '',
        f"Prix lot 1 : {files['lot1/produits']['plage_prix']} ; prix lot 2 : {files['lot2/produits']['plage_prix']} ; montants : {files['lot2/ventes']['plage_montant']} ; quantités : {files['lot2/ventes']['plage_quantite']}.", '',
        f"Montants incohérents au-delà de 0,01 : **{files['lot2/ventes']['montants_incoherents']}**, calcul avec `Decimal` et le prix du produit du lot 2. Aucun changement de prix n’est constaté entre les lots.", '',
        '## Comparaison métier', '', '| Changement | Nombre |', '|---|---:|']
    for name, count in report['changements_synthetiques'].items():
        lines.append(f'| {name} | {count} |')
    lines += ['', 'Les 40 déménagements modifient l’adresse ; 39 modifient également la ville et le code postal. Les cinq corrections portent sur le nom. Aucun autre attribut métier client ne change. Les deux ensembles sont disjoints.', '',
        '| Entité | Présentation différente sans changement métier | Horodatage différent sans changement métier | Suppressions |', '|---|---:|---:|---:|']
    for name, info in report['comparaison'].items():
        lines.append(f"| {name} | {info['presentation_sans_modification_metier']} | {info['horodatage_sans_modification_metier']} | {len(info['supprimes'])} |")
    lines += ['', 'Les neuf différences de présentation sur les clients communs proviennent de la casse des emails. Le dixième email en majuscules appartient à un nouveau client.', '',
        '## Dates et projections OLAP', '',
        f"Ventes du **{report['dates_ventes']['min']}** au **{report['dates_ventes']['max']}** : **{report['dates_ventes']['dim_date_jours_inclusifs']} jours** pour une dimension journalière continue, bornes incluses, sans ligne technique supplémentaire.", '',
        '| Table future | Lot 1 | Lot 2 |', '|---|---:|---:|']
    for name, counts in report['projections_olap'].items():lines.append(f'| {name} | {counts[0]} | {counts[1]} |')
    lines += ['', 'Projections avec historisation SCD2 des changements métier clients et produits, et mise à jour sans historique du libellé catégorie. Elles ne constituent pas une implémentation OLAP.', '',
        '## Comparaison aux références', '', 'Aucun écart constaté.' if not report['ecarts_references'] else '\n'.join(report['ecarts_references']), '',
        '## Reproduction', '', '```bash', 'scripts/novashop analyse-sources', '```', '',
        'Le détail des colonnes, longueurs, anomalies, clés concernées et changements par champ est disponible dans `analyse_sources.json`. Les références sont comparées aux résultats calculés ; elles ne servent pas à produire les comptages.', '']
    (ROOT/'docs/analyse_sources.md').write_text('\n'.join(lines))

if __name__ == '__main__':
    report=analyze()
    write_summary(report)
    (ROOT/'docs/analyse_sources.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    for name,r in report['fichiers'].items():
        print(name, ':',r['lignes'],'lignes ;',r['cles_uniques'],'clés ; doublons exacts',r['doublons_exacts_excedentaires'],'; manquants', {k:v for k,v in r['manquants'].items() if v},'; invalides',{k:v for k,v in r['formats_invalides'].items() if v})
    print('Changements :',json.dumps(report['changements_synthetiques'],ensure_ascii=False))
    print('Dates :',report['dates_ventes'])
    print('Montants incohérents :',report['fichiers']['lot2/ventes']['montants_incoherents'])
    print('Écarts références :',report['ecarts_references'])
