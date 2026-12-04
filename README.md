# NovaShop

Projet individuel Data Engineer : chaîne cible CSV → PostgreSQL OLTP → PostgreSQL OLAP, avec transformations dbt, orchestration Airflow et restitution Streamlit.

## Infrastructure initiale

Une instance PostgreSQL 16 dans Docker Compose, projet `simplon-novashop`, réseau et volume propres. Trois bases : `novashop_oltp`, `novashop_olap`, `airflow_meta`.
Les comptes `novashop_etl`, `novashop_dbt` et `novashop_airflow` sont non superutilisateurs. ETL accède aux deux bases métier ; dbt uniquement à OLAP ; Airflow uniquement à ses métadonnées. Le compte administrateur est réservé à l'initialisation et à l'administration.

Trois projets uv indépendants sous WSL, Python 3.12.12 : racine (pandas, psycopg, Streamlit, pytest), `dbt/` et `airflow/`. Chaque projet possède son `uv.lock`. Airflow utilise les contraintes officielles conservées dans `airflow/constraints.txt` et déclarées dans son projet uv.
Airflow utilise LocalExecutor, une concurrence de deux tâches, un API server, un scheduler et un DAG processor. Aucun DAG métier ni chargement CSV n'est encore fourni. Le triggerer sera nécessaire si des tâches différables sont ajoutées.

## Prérequis et démarrage

Depuis Ubuntu WSL : Docker Desktop démarré avec intégration Ubuntu, uv disponible et Python 3.12.12 installé. Exécuter depuis la racine du dépôt :

```bash
python3 scripts/configure.py
scripts/novashop install
scripts/novashop postgres-start
scripts/novashop check
scripts/novashop dbt-debug
scripts/novashop airflow-init
scripts/novashop airflow-start
```

La configuration locale est générée sans afficher les secrets. Les valeurs d'exemple figurent dans `.env.example`. `scripts/configure.py` ne remplace pas une configuration existante. Les ports peuvent être ajustés dans `.env` avant démarrage.

PostgreSQL : `127.0.0.1:5433`. Airflow : http://127.0.0.1:8081 ; utilisateur `admin`. Le mot de passe généré par SimpleAuthManager est accessible localement dans `.local/airflow/simple_auth_manager_passwords.json.generated` ; ce fichier ne doit jamais être publié. L'authentification simple convient à cet environnement étudiant local.

Les processus Airflow tournent en arrière-plan ; journaux dans `logs/`, PID dans `.local/airflow/`. Un démarrage signalé ne garantit pas la disponibilité immédiate : vérifier l'interface et `curl --fail http://127.0.0.1:8081/api/v2/monitor/health`.

```bash
scripts/novashop airflow-stop  # Airflow NovaShop uniquement
scripts/novashop stop          # Airflow et PostgreSQL NovaShop ; volume conservé
```

Les scripts calculent les chemins depuis la racine. Les futurs appels ETL utiliseront `.venv/bin/python`, et dbt `dbt/.venv/bin/dbt`, avec leurs chemins absolus calculés à l'exécution.

## Données, sécurité et limites

Les répertoires `sources/`, `src/`, `sql/`, `dbt/`, `airflow/dags/`, `dashboard/`, `scripts/`, `tests/`, `docs/screenshots/`, `logs/`, `rejects/` et `backups/` séparent les usages. Les répertoires vides ne sont pas suivis par Git.
Les CSV sources originaux ne doivent jamais être modifiés. Les données métier fictives peuvent être versionnées. Les secrets, environnements, journaux techniques et sauvegardes sont ignorés par défaut ; seuls des exports explicitement contrôlés pourront être ajoutés ultérieurement.

Les scripts SQL d'initialisation ne s'exécutent que sur un volume neuf. Modifier `.env` ne change pas les mots de passe déjà enregistrés dans PostgreSQL. Ne pas supprimer le volume pour appliquer une modification de configuration.

cron, les clients PostgreSQL natifs, `.pgpass`, les sauvegardes, Slack, les modèles métier et le dashboard seront configurés aux étapes suivantes. WSL et Docker doivent rester actifs pour les services locaux.

## Analyse des sources et schéma OLTP

Les sept CSV fictifs sont conservés sans transformation dans `sources/lot1/` et `sources/lot2/`. Leurs empreintes SHA-256 figurent dans `docs/integrite_sources.json`.

```bash
scripts/novashop analyse-sources
scripts/novashop oltp-schema
scripts/novashop oltp-test
scripts/novashop oltp-verify
python3 scripts/check_git.py
```

L’analyse produit une [synthèse](docs/analyse_sources.md) et un rapport détaillé JSON. Le [modèle OLTP](docs/modele_oltp.md) décrit les relations, types et contraintes. Le schéma s’applique sur la base existante avec le compte ETL, sans suppression de volume ni chargement métier. Les tests s’exécutent dans des transactions annulées. Les requêtes de `sql/verify_oltp.sql` permettent de vérifier les quatre tables et leurs contraintes.

## Contrôle des secrets avant commit

Installer le contrôle local avec `python3 scripts/install_security.py`, puis exécuter `python3 scripts/check_git.py`. Le hook analyse l'index avec Gitleaks et les règles locales, sans afficher de valeurs sensibles. L'audit historique utilise `python3 scripts/check_git.py --history`. La procédure et ses limites figurent dans [la documentation de sécurité](docs/securite_git.md).

## ETL CSV vers OLTP

```bash
scripts/novashop etl-test  # bases temporaires isolées, supprimées après les tests
scripts/novashop etl 1    # chargement de l’état initial métier
```

L’ETL accepte les lots 1 et 2, dans l’ordre catégories → clients → produits → ventes. Le lot 2 reste réservé aux tests isolés à cette étape ; ne pas le charger dans la base métier avant l’initialisation des snapshots. Les sources sont lues en texte avec pandas après validation stricte de leur structure CSV, sans transformation des originaux.

Les noms sont nettoyés et mis en majuscules, les prénoms avec une initiale majuscule, les emails en minuscules. Téléphone vide → NULL ; code postal textuel de cinq chiffres ; dates et updated_at convertis sans remplacer l’horodatage source. Les calculs monétaires utilisent Decimal et une tolérance absolue de 0,01. Les dates de vente futures, prix non positifs, quantités non entières ou non positives, et références absentes sont rejetés individuellement.

Les lignes invalides sont écartées avant dédoublonnage des lignes valides. La ligne au updated_at le plus récent est retenue ; à égalité, la dernière position du CSV gagne. La même règle déterministe s’applique aux autres entités ; les ventes sans updated_at conservent la dernière position. Les compteurs distinguent invalides, doublons, insertions, mises à jour et lignes inchangées. Une vente déjà chargée est toujours ignorée. Les clients, catégories et produits inchangés ne sont pas réécrits, y compris leur date_traitement. Aucun élément absent du lot n’est supprimé.

Une transaction est validée par fichier ; une erreur technique annule le fichier courant, est journalisée sans détails de connexion et provoque un échec non nul. Les fichiers antérieurs validés restent chargés : la relance idempotente permet la reprise. Un fichier obligatoire absent ou mal structuré est bloquant. L’absence de ventes.csv au lot 1 est normale et produit un statut skip.

Les rejets individuels conservent les champs source et leur motif dans `rejects/lotN_table_execution.jsonl`. Les noms d’exécution sont uniques ; les exécutions précédentes ne sont pas écrasées. Ces fichiers restent locaux. Les tests emploient leurs propres journaux et rejets ; leur synthèse locale figure dans `.local/etl-tests/`.

`logs/etl_log.csv` est un journal append-only à une entrée par fichier et étape. Colonnes : date_traitement, pipeline, etape, fichier_entree, cible, heure_debut, heure_fin, duree_s, lignes_traitees, lignes_rejetees, statut, message. Les heures sont en UTC, la durée en secondes et les chemins source relatifs. lignes_traitees compte toutes les lignes lues ; lignes_rejetees compte uniquement les invalides, sans les doublons. Les autres compteurs et l’identifiant d’exécution sont dans message. Statuts : ok, skip, error. Les identifiants `novashop_csv_oltp` et `load_categories`, `load_clients`, `load_produits`, `load_ventes` sont réutilisables par l’orchestrateur futur.

## Entrepôt analytique et dbt

```bash
scripts/novashop warehouse-init   # schémas, permissions et tables staging
scripts/novashop etl2             # transfert → snapshots → modèles → tests
scripts/novashop warehouse-verify
scripts/novashop warehouse-test   # tests avec bases temporaires isolées
scripts/novashop dbt-docs
```

Les étapes sont également disponibles séparément : `staging`, `dbt-snapshot`, `dbt-run`, `dbt-test`. Les commandes normales n’utilisent jamais full-refresh. L’état métier de cette étape reste limité au lot 1. Les profils dbt demeurent locaux ; DBT_DATABASE permet de cibler les bases isolées pendant les tests.

Le [modèle OLAP](docs/modele_olap.md) présente le flocon, les schémas physiques, SCD1/SCD2, les faits incrémentaux, la journalisation et les commandes de génération du lineage. Le journal CSV est commun aux deux ETL ; pour une source PostgreSQL, fichier_entree contient le nom de relation.

## Validation de l’historisation

L’état métier contient désormais le lot 2 ; les versions du lot 1 sont conservées. Les preuves avant/après, exemples réels, montants et résultats d’idempotence figurent dans [validation_historisation.md](docs/validation_historisation.md).

```bash
scripts/novashop history-verify   # requêtes SQL en lecture seule
scripts/novashop history-compare # comparaison avec les preuves locales conservées
scripts/novashop dbt-docs
```

La génération de documentation et la consultation locale du lineage suivent les commandes du [modèle OLAP](docs/modele_olap.md). Les captures de preuve, journaux et artefacts restent locaux ; aucun full-refresh n’est nécessaire.

## Airflow et notifications

Le DAG `novashop_pipeline` orchestre les commandes existantes chaque jour à 8 h Europe/Paris, avec suivi persistant des lots et reprise après échec.

```bash
scripts/novashop airflow-check
scripts/novashop airflow-cli dags trigger novashop_pipeline
scripts/novashop airflow-cli dags trigger novashop_pipeline --conf '{"replay_lot":2}'
scripts/novashop airflow-demo
```

Les procédures d’initialisation, lancement, journalisation, démonstration d’échec et configuration Slack figurent dans [orchestration.md](docs/orchestration.md). Le webhook reste local ; sans configuration, les tests simulés sont disponibles mais la réception réelle reste à vérifier. Les traitements planifiés nécessitent Windows, WSL, Docker et les composants Airflow en fonctionnement.

## Accès PostgreSQL métier

```bash
scripts/novashop roles-setup
scripts/novashop roles-test
scripts/novashop roles-demo
scripts/novashop role-psql --role analyst --database novashop_olap
```

Engineer administre les objets des deux bases métier par héritage des propriétaires ; analyst lit uniquement OLAP. Les groupes sont NOLOGIN, les comptes de démonstration et secrets locaux sont distincts des comptes techniques. La [matrice des permissions](docs/roles_et_permissions.md) décrit les propriétaires, droits futurs, contrôles et procédures de démonstration.

## Sauvegardes et restauration

```bash
scripts/novashop backup-setup
scripts/novashop backup-full
scripts/novashop backup-partial
scripts/novashop backup-cron install
scripts/novashop backup-status
```

Les sauvegardes custom, pgpass privé, rétention, commandes cron et restaurations en bases temporaires sont décrits dans [sauvegardes_restauration.md](docs/sauvegardes_restauration.md). Les dumps restent locaux. Cron nécessite WSL et PostgreSQL disponibles ; aucun rattrapage automatique n’est garanti.

## Supervision SLA et dashboard

```bash
scripts/novashop monitoring-setup
scripts/novashop dashboard-start
scripts/novashop dashboard-test
scripts/novashop dashboard-stop
```

Le dashboard local est sur http://127.0.0.1:8501 ; le port est configurable avec `dashboard-start --port 8502`. Il lit l’API Airflow avec un viewer et l’OLAP avec analyst, sans utiliser l’administrateur. La première activation du viewer nécessite le redémarrage Airflow indiqué dans [sla.md](docs/sla.md).

Six SLI, seuils SLO, filtres, formules, données manquantes et limites WSL sont documentés dans [sla.md](docs/sla.md). Le délai des nouveaux lots reste non mesurable tant qu’aucun nouveau lot n’a été horodaté ; les mesures passées ne sont pas reconstruites.
