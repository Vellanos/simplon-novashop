# Entrepôt analytique NovaShop

## Architecture et relations

```mermaid
erDiagram
    dim_categorie ||--o{ dim_produit : classe
    dim_client ||--o{ fct_ventes : concerne
    dim_produit ||--o{ fct_ventes : concerne
    dim_date ||--o{ fct_ventes : date
    dim_client {
        text client_sk PK
        integer client_id
        timestamp date_debut_validite
        timestamp date_fin_validite
        boolean est_courant
    }
    dim_produit {
        text produit_sk PK
        integer produit_id
        integer categorie_id FK
        numeric prix
        boolean est_courant
    }
    dim_categorie {
        integer categorie_id PK
        text libelle
    }
    dim_date {
        integer date_id PK
        date date_complete
        integer annee
        integer trimestre
        integer mois
        integer jour_semaine
    }
    fct_ventes {
        integer vente_id PK
        text client_sk FK
        text produit_sk FK
        integer date_id FK
        integer quantite
        numeric montant
    }
```

Les relations du diagramme sont vérifiées par les tests dbt ; les clés des dimensions ne sont pas des contraintes SQL physiques. Les faits disposent également d’un index unique physique sur vente_id.

## Schémas et transfert

`staging` contient les quatre tables, avec les mêmes colonnes et types que l’OLTP. Les quatre lectures ont lieu dans une seule transaction REPEATABLE READ, READ ONLY. Les lignes sont conservées en mémoire, ce qui est adapté aux volumes du projet. Une transaction distincte sur OLAP tronque ensemble les quatre tables staging, les remplit et compare les effectifs avant validation. Une erreur annule tout le rafraîchissement. Les schémas snapshots et marts ne sont jamais vidés par le transfert.

Le compte ETL possède staging et conserve uniquement SELECT/INSERT/DDL nécessaires dans ce schéma. Le compte dbt possède snapshots et marts et dispose de SELECT sur staging, sans droit INSERT. L’administrateur intervient uniquement pour l’initialisation des schémas et permissions. `scripts/novashop warehouse-init` est relançable ; le transfert n’exige ensuite aucun compte administrateur.

## Historisation et matérialisation

- `snap_clients` surveille nom, prenom, email, telephone, adresse, ville, code_postal et date_naissance.
- `snap_produits` surveille libelle, categorie_id et prix.
- La stratégie check exclut updated_at et date_traitement. Les débuts/fins de validité et dbt_scd_id proviennent exclusivement du mécanisme natif dbt, sans reconstruction depuis les dates source. Aucun comportement de suppression n’est activé.
- `dim_client` et `dim_produit` projettent chaque version ; client_sk et produit_sk reprennent dbt_scd_id. La fin de validité NULL désigne la version courante.
- `dim_categorie` reflète le dernier libellé, sans historique (SCD1).
- `dim_date` utilise YYYYMMDD comme identifiant et generate_series sur les dates de vente extrêmes incluses. Le jour de semaine suit ISO : lundi 1, dimanche 7. Sans vente, la relation existe mais reste vide.
- `fct_ventes` est incrémentale append : seules les ventes absentes de la cible sont insérées, rattachées aux versions courantes à cet instant. La date de vente ne sert pas au choix de version. Les faits existants ne sont pas mis à jour. La configuration full_refresh=false protège ce modèle des reconstructions normales.

La macro generate_schema_name résout directement les schémas personnalisés : marts pour les modèles, snapshots pour les captures. Les sources désignent staging. Aucun préfixe public_ n’est ajouté. source() et ref() décrivent les dépendances dans le manifest et le lineage.

## Journalisation et tests

Le journal CSV existant est partagé avec ETL 1 via src/journal.py. Le pipeline OLAP est novashop_oltp_olap. La colonne fichier_entree contient ici une relation PostgreSQL, et non un chemin CSV. Pour les modèles dbt, elle contient les relations amont issues du manifest. Les cibles sont les véritables relations construites.

Les transferts enregistrent les volumes source/cible et la durée de la transaction commune. Les modèles et snapshots enregistrent l’effectif total de leur relation après exécution, pas seulement les nouvelles lignes ; les tests enregistrent zéro ligne métier, leur statut et leur durée réelle. Les temps des nœuds dbt proviennent de run_results.json. Une erreur technique retourne un code non nul et ne publie aucune chaîne de connexion dans le journal.

Les tests contrôlent clés, relations, versions courantes uniques, validités et chevauchements, ainsi que la couverture de toutes les ventes staging. Ils restent valides avec des tables vides. Les tests Python utilisent des bases source/cible temporaires dédiées et des données artificielles ; ils vérifient atomicité, lecture cohérente, permissions, captures stables et faits immuables. Ils ne chargent jamais le lot 2 dans les bases métier.

## Captures et lineage

```bash
scripts/novashop warehouse-verify
scripts/novashop dbt-docs
# Depuis la racine, dans le même terminal WSL :
set -a; source .env; set +a
export DBT_PROFILES_DIR="$PWD/dbt"
dbt/.venv/bin/dbt docs serve --project-dir dbt --host 127.0.0.1 --port 8082
```

Les artefacts manifest, catalogue, run_results et site HTML restent dans dbt/target, ignoré par Git. Le serveur de documentation peut être arrêté avec Ctrl+C.

Le [dictionnaire OLAP](dictionnaire_olap.md) complète les types et descriptions de toutes les colonnes des marts. Les YAML décrivent aussi chaque colonne staging et snapshot, sa granularité et sa stratégie.
