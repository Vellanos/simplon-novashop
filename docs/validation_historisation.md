# Validation de l’historisation NovaShop

## États observés

| Relation | Lot 1 | Lot 2 | Relance lot 2 |
|---|---:|---:|---:|
| oltp.categories | 8 | 9 | 9 |
| oltp.clients | 500 | 550 | 550 |
| oltp.produits | 80 | 85 | 85 |
| oltp.ventes | 0 | 5000 | 5000 |
| staging.clients | 500 | 550 | 550 |
| staging.categories | 8 | 9 | 9 |
| staging.produits | 80 | 85 | 85 |
| staging.ventes | 0 | 5000 | 5000 |
| snapshots.snap_clients | 500 | 595 | 595 |
| snapshots.snap_produits | 80 | 95 | 95 |
| marts.dim_client | 500 | 595 | 595 |
| marts.dim_produit | 80 | 95 | 95 |
| marts.dim_categorie | 8 | 9 | 9 |
| marts.dim_date | 0 | 655 | 655 |
| marts.fct_ventes | 0 | 5000 | 5000 |

Dates réelles des contrôles :
- Lot 1 : 2026-12-01 10:41:47.132038+00:00
- Lot 2 : 2026-12-01 10:42:54.467581+00:00
- Relance : 2026-12-01 10:43:22.298752+00:00

## SCD2 et SCD1

- clients : 550 versions courantes et 45 historiques ; toutes les anciennes clés et dates de début sont conservées.
- produits : 85 versions courantes et 10 historiques ; toutes les anciennes clés et dates de début sont conservées.

40 déménagements et 5 corrections de noms créent 45 nouvelles versions clients ; 50 nouveaux identifiants sont ajoutés. Les produits comptent 10 recatégorisations et 5 nouveaux identifiants. Les changements sont contrôlés par comparaison des anciennes et nouvelles versions en SQL, indépendamment des chiffres de référence. Les anciennes catégories des produits sont conservées dans leurs versions fermées.

Les anciennes versions se ferment exactement au début de la nouvelle. Chaque version reçoit une clé différente ; une seule version est courante par identifiant. Les tests dbt contrôlent les dates et les chevauchements. Les dimensions correspondent exactement aux clés, attributs et dates des snapshots.

Une catégorie est ajoutée et un libellé est renommé en SCD1. dim_categorie conserve un seul libellé par identifiant, sans version historique.

## Exemples réels avant et après

### client adresse

| client_id | client_sk | nom | prenom | adresse | ville | code_postal | date_debut_validite | date_fin_validite | est_courant |
|---|---|---|---|---|---|---|---|---|---|
| 108 | 9d7c9212e39983d1a4d468e183865e23 | DUBOIS | Kevin | 12 rue du Moulin | Strasbourg | 67000 | 2026-12-01 10:24:16.768108 | 2026-12-01 10:42:44.611961 | False |
| 108 | df4e66cca282ab78221e21b0fb3da242 | DUBOIS | Kevin | 25 rue de la République | Nice | 06000 | 2026-12-01 10:42:44.611961 | NULL | True |

### client nom

| client_id | client_sk | nom | prenom | adresse | ville | code_postal | date_debut_validite | date_fin_validite | est_courant |
|---|---|---|---|---|---|---|---|---|---|
| 14 | 76b106cc92c7ea848ac9a1e2012da6de | DURND | Lucas | 81 rue des Lilas | Marseille | 13006 | 2026-12-01 10:24:16.768108 | 2026-12-01 10:42:44.611961 | False |
| 14 | 2a171595584c0fe0d89db042826fb14a | DURAND | Lucas | 81 rue des Lilas | Marseille | 13006 | 2026-12-01 10:42:44.611961 | NULL | True |

### produit categorie

| produit_id | produit_sk | libelle | categorie_id | prix | date_debut_validite | date_fin_validite | est_courant |
|---|---|---|---|---|---|---|---|
| 12 | 85d966213beec4013a49768240f48a0c | Jean droit | 2 | 99.34 | 2026-12-01 10:24:16.768909 | 2026-12-01 10:42:44.613225 | False |
| 12 | 633588a2e2725f7c05d751ed4ccdb7de | Jean droit | 7 | 99.34 | 2026-12-01 10:42:44.613225 | NULL | True |

### categorie libelle

| etat | categorie_id | libelle |
|---|---|---|
| lot 1 | 7 | Sport |
| lot 2 | 7 | Sport et loisirs |

## Vérification des ventes

Les 5000 faits possèdent 5000 identifiants distincts. Quantités, montants, identifiants clients/produits et dates correspondent ligne par ligne à l’OLTP. Somme exacte OLTP = OLAP : **746503.79**. Aucun fait orphelin.

Les faits sont rattachés aux versions courantes au moment de leur insertion, conformément au modèle. Ils ne recherchent pas une version valide à la date historique de vente. Le calendrier contient 655 jours consécutifs du 15 janvier 2024 au 30 octobre 2025 inclus.

## Relance et tests

La relance complète ETL 1 lot 2 → transfert → snapshots → modèles → tests conserve les volumes et les empreintes de toutes les lignes des 11 relations OLAP. Les clés, dates de validité et faits sont identiques. Les empreintes des quatre tables OLTP sont également identiques, ce qui inclut updated_at et date_traitement.

Les tests isolés vérifient une modification de prix seule, l’absence de version due aux seules métadonnées techniques, la conservation des anciennes clés des faits existants et l’utilisation des versions courantes pour une nouvelle vente. Aucune modification artificielle n’est exécutée dans les bases métier.

Résultats : **52 tests Python réussis**, incluant les contrôles isolés renforcés, et **37 tests dbt réussis** sur le véritable entrepôt après historisation. Les quatre sources, deux snapshots et cinq modèles ainsi que leurs dépendances source()/ref() ont été vérifiés dans le manifest. Aucun écart constaté.

## Reproduction et preuves

```bash
scripts/novashop history-verify
scripts/novashop history-compare
scripts/novashop dbt-test
scripts/novashop dbt-docs
```

Les requêtes sont dans sql/verify_history.sql. Les preuves ciblées avant/après, clés, dates et empreintes sont conservées dans .local/history_validation ; il ne s’agit pas de sauvegardes complètes. La capture de chaque phase refuse d’écraser une preuve existante. Le rapport contient les résultats utiles sans dépendre de l’accès aux fichiers locaux.

Le modèle OLAP et les commandes de consultation du lineage sont décrits dans [modele_olap.md](modele_olap.md). Les artefacts dbt restent ignorés par Git.
