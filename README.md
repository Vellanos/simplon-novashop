# NovaShop

Projet individuel Data Engineer Simplon : CSV → PostgreSQL OLTP → staging → snapshots dbt → entrepôt en flocon, orchestré avec Airflow et supervisé dans Streamlit.

## État fonctionnel

Les lots 1 et 2 sont chargés. L’entrepôt conserve le lot 1 et les changements du lot 2 : **595 versions clients, 95 versions produits, 9 catégories, 655 dates et 5 000 ventes**, total exact **746503,79**. Le modèle de faits rattache les nouvelles ventes aux versions courantes au chargement, sans modifier les faits déjà insérés.

ETL, historisation, rôles, sauvegardes/restaurations, cron et dashboard ont été validés. La dernière validation globale comprend 146 tests Python et 37 tests dbt réussis. La réception d’une alerte Slack a été confirmée par un test manuel déclaré par le porteur du projet ; aucune capture de cette notification n’est jointe au rendu. Aucun engagement de disponibilité 24 h/24 n’est revendiqué.

## Architecture et environnement

- Python 3.12.12 avec uv ; trois environnements indépendants : racine, dbt et Airflow, chacun avec son uv.lock.
- PostgreSQL 16.16 dans Docker Compose, projet isolé simplon-novashop ; bases novashop_oltp, novashop_olap, airflow_meta et volume persistant.
- dbt Core 1.12.7 / dbt-postgres 1.11.0 ; Airflow 3.4.0, LocalExecutor avec deux tâches simultanées ; Streamlit 1.67.0.
- Endpoints locaux : PostgreSQL 5433, Airflow 8081, dashboard 8501 ; documentation dbt 8082 lorsqu’elle est servie.
- Comptes techniques séparés ; engineer et analyst pour les accès métier ; backup en lecture OLAP ; viewer API pour la supervision.

Windows, WSL, Docker et les services requis doivent être disponibles. Les ports sont locaux et configurables. Les fichiers sensibles et états locaux ne sont pas versionnés.

## Exploitation courante

Depuis la racine du dépôt WSL, sur une installation existante :

```bash
scripts/novashop postgres-start
scripts/novashop airflow-start
scripts/novashop dashboard-start
scripts/novashop check
scripts/novashop warehouse-verify
```

La première installation, l’initialisation ordonnée des snapshots et les dix cas d’usage sont décrits dans le **[guide d’exploitation](docs/guide_exploitation.md)**. Ne pas rejouer le bootstrap lot 1 sur l’installation déjà validée. Les migrations Airflow et scripts d’initialisation ne remplacent pas une migration de schéma métier.

## Documentation par besoin

| Besoin | Document |
|---|---|
| Installer, démarrer, traiter ou diagnostiquer | [Guide d’exploitation](docs/guide_exploitation.md) |
| Transformations, dédoublonnage, erreurs et compteurs | [Fonctionnement des ETL](docs/etl.md) |
| Comprendre les CSV et leurs anomalies | [Analyse des sources](docs/analyse_sources.md) |
| Tables transactionnelles, types et contraintes | [Modèle et dictionnaire OLTP](docs/modele_oltp.md) |
| Flocon, captures et stratégie incrémentale | [Modèle OLAP](docs/modele_olap.md) |
| Types et descriptions des dimensions/faits | [Dictionnaire OLAP](docs/dictionnaire_olap.md) |
| Preuves réelles de la transition lot 1 → lot 2 | [Validation de l’historisation](docs/validation_historisation.md) |
| DAG, lots, reprises, journaux et Slack | [Orchestration](docs/orchestration.md) |
| Permissions, propriétaires et comptes de démonstration | [Rôles et permissions](docs/roles_et_permissions.md) |
| Archives, pgpass, cron, rétention et récupération | [Sauvegardes et restauration](docs/sauvegardes_restauration.md) |
| Formules SLI/SLO et dashboard | [SLA pédagogique](docs/sla.md) |
| Registre pédagogique, droits, SCD2 et conservation | [RGPD](docs/rgpd.md) |
| Priorités P1/P2/P3 et opérations récurrentes proposées | [Maintenance](docs/maintenance.md) |
| Adapter un contrat CSV ou une dimension | [Évolution des sources](docs/evolution_sources.md) |
| Contrôles de secrets et historique Git | [Sécurité Git](docs/securite_git.md) |

## Données, sécurité et contribution

Les sept CSV fictifs de sources/lot1 et sources/lot2 restent strictement inchangés ; leurs empreintes sont dans docs/integrite_sources.json. Ils peuvent être versionnés pour cet exercice. De véritables données personnelles ne doivent pas être publiées dans ce dépôt public.

.env, pgpass, profils sensibles, secrets Streamlit/Airflow, environnements, journaux, rejets de test et dumps non contrôlés restent locaux selon les règles de publication. Les dumps, journaux opérationnels, captures et archives de rendu restent hors Git ; ils sont réunis dans le rendu local contrôlé. Les rejets métier sont sensibles dans un contexte réel et ne doivent pas être publiés sans contrôle.

```bash
python3 scripts/install_security.py
python3 scripts/check_git.py
python3 scripts/check_git.py --staged
python3 scripts/check_git.py --history
```

Le hook vérifie l’index avec Gitleaks et les règles locales, sans valeurs sensibles affichées. Aucun secret, même fictif, ne doit être écrit en dur. Les procédures documentaires proposées ne sont pas des purges ni des interventions déjà réalisées.

## Tests et documentation générée

Les tests doivent correspondre au changement : ne pas relancer tous les tests pour une correction rédactionnelle. Les tests de données utilisent des bases ou fichiers isolés et annulent les modifications sur les objets métier.

```bash
scripts/novashop dbt-test
scripts/novashop dbt-docs
```

Les descriptions, types, clés, granularités et stratégies figurent dans les YAML dbt ; source() et ref() portent le lineage. Les artefacts de dbt/target sont générés localement et ignorés. La procédure de consultation est dans le modèle OLAP. Les résultats passés datés constituent des preuves d’exécution, pas des mesures actuelles à recopier dans le dashboard.

## Validation et rendu

La [matrice de validation finale](docs/validation_finale.md) rassemble les preuves techniques et les limites acceptées. Le [guide de démonstration](docs/guide_demonstration.md) décrit les trois captures retenues et les commandes de consultation. Les six dossiers et leur README sont réunis dans NovaShop_Livrables_Simplon.zip, à la racine du projet, hors Git. Le dépôt GitHub contient le code, les sources fictives et la documentation reproductible.

Deux limites sont acceptées : aucune capture Slack n’est jointe pour le test manuel déclaré ; le délai de traitement des nouveaux lots reste non mesurable faute d’événements horodatés suffisants. La collecte est prévue pour les prochains lots, sans reconstitution artificielle de l’historique.
