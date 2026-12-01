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
