# SLA pédagogique et supervision NovaShop

## Engagement et périmètre

Un SLA est un engagement de niveau de service. Un SLO est un objectif mesurable de ce service. Un SLI est la mesure effectivement observée qui permet de comparer le résultat à l’objectif.

Le SLA NovaShop est un cadre pédagogique, sans engagement contractuel réel. Il couvre la détection et le traitement CSV → OLTP → OLAP, les contrôles dbt et la disponibilité de sauvegardes lisibles. Le DAG est prévu chaque jour à 8 h Europe/Paris ; les sauvegardes complètes le dimanche à 2 h et partielles chaque jour à 3 h.

Windows, WSL, Docker, PostgreSQL, cron et les composants Airflow doivent fonctionner. Le PC arrêté ne fournit pas de service disponible 24 h/24. Les objectifs ne constituent donc ni une promesse de haute disponibilité ni une preuve que les tâches planifiées ont effectivement eu lieu : seuls les événements observés sont mesurés. Une absence d’événement n’est jamais convertie en succès.

## Sources et période

La supervision lit l’API publique Airflow 3.4 avec un utilisateur viewer distinct, logs/etl_log.csv, logs/backup_log.csv et .local/orchestration/lots.json. Les volumes DWH sont lus avec le compte analyst et une transaction SQL explicitement en lecture seule. Aucun droit du rôle analyst sur airflow_meta n’est ajouté.

Les filtres sont des fenêtres glissantes de 7 jours, 30 jours ou tout l’historique, bornées à l’instant d’actualisation UTC. Les heures sont affichées en Europe/Paris. Les indicateurs historiques suivent ce filtre ; les âges des sauvegardes et les volumes restent des états actuels. Les timestamps sans fuseau, s’il en existe dans un ancien journal, sont interprétés UTC. Les sources actuelles incluent leur décalage explicite.

Les seuils sont centralisés dans dashboard/monitoring.py, dictionnaire SLO. Les tests de calcul n’utilisent aucune donnée artificielle dans les fichiers opérationnels.

## Six indicateurs

| SLI | Formule et source | Unité | Période | SLO | Données manquantes |
|---|---|---|---|---|---|
| Réussite des pipelines | 100 × nombre de DAG runs success / nombre de DAG runs success ou failed, API Airflow | % | Début d’exécution dans la fenêtre | ≥ 99 % | Non mesurable sans API ou sans exécution complète admissible |
| Durée du pipeline | Maximum de end_date − start_date des mêmes exécutions complètes, attente et retries inclus | secondes | Début d’exécution dans la fenêtre | ≤ 300 s | Non mesurable si aucune exécution ou une durée nécessaire manque/est invalide |
| Rejet ETL | 100 × somme lignes_rejetees / somme lignes_traitees, uniquement CSV → OLTP | % | Date du journal dans la fenêtre | ≤ 1 % | Non mesurable si journal absent, compteurs invalides, identifiant d’exécution absent ou dénominateur nul |
| Délai après détection | Maximum de validated_at − detected_at des nouveaux lots ; pour un lot encore en attente, now − detected_at donne son délai écoulé | heures | Première détection dans la fenêtre | ≤ 24 h | Non mesurable sans nouveau lot horodaté ; aucune reconstruction historique |
| Âge sauvegarde complète | now − heure_fin du dernier succès full connu, journal des sauvegardes | heures | État actuel, tout l’historique | ≤ 168 h, soit 7 jours | Non mesurable sans succès daté exploitable ou si la date est future |
| Âge sauvegarde partielle | now − heure_fin du dernier succès snapshots connu | heures | État actuel, tout l’historique | ≤ 24 h | Même règle |

Le délai d’un lot en attente est un âge déjà écoulé, pas une durée finale prédite. Le seuil devient non conforme dès qu’il dépasse 24 heures. Les lots 1 et 2 ont été chargés avant cette collecte : aucune date de détection initiale n’a été inventée et leurs relances ne deviennent pas des nouveaux lots.

## Règles de comptage

Seul novashop_pipeline alimente les mesures de pipelines. novashop_error_demo est exclu. Les exécutions déclarées monitoring_scope=test et les identifiants commençant par test__ ou isolated__ sont exclus selon la convention des tests. Les relances réelles du dernier lot sont incluses ; elles ne sont pas des tests isolés.

Airflow peut classer success un DAG dont toutes les tâches sont skipped. La supervision lit donc aussi les états des tâches : lorsque detect_lot est skipped et le DAG success, l’exécution est classée ignorée, exclue du taux de réussite et du maximum des durées complètes. running et queued sont également exclus du dénominateur. Un taux de tâches réussies n’est jamais présenté comme taux de pipelines réussis.

Le rejet utilise uniquement les traces CSV → OLTP, avec pipeline historique novashop_csv_oltp ou tâche Airflow csv_to_oltp. La dernière trace de chaque fichier/cible pour une même exécution est retenue pour éviter de multiplier les compteurs lors des retries. L’identifiant provient de dag_run, ou de l’identifiant execution pour les commandes historiques hors Airflow. Le dénominateur est le nombre brut de lignes lues ; les doublons éliminés ne sont pas des invalides rejetés. Les lignes skipped ne contribuent pas au calcul. Les journaux de tests isolés et de démonstration ne sont pas lus.

Les nouvelles dates de détection sont conservées dans le suivi persistant à la première sélection d’un lot suivant. Elles ne changent pas après un échec ou une reprise. La date de validation est enregistrée seulement à la réussite finale. Cette collecte ajoute uniquement des métadonnées locales ; elle ne change pas les données métier. La date historique des ventes ne sert jamais à mesurer la fraîcheur opérationnelle du pipeline.

## Lecture seule et sécurité

Le dashboard emploie le compte SQL nova_demo_bob via un pgpass local privé. L’API utilise nova_monitor, rôle natif SimpleAuthManager viewer, sans accès d’écriture. Ce rôle peut lire DAG, assets et pools ; SimpleAuthManager ne permet pas de restriction plus fine par DAG. Le client de supervision ne demande que les DAG runs et tâches de novashop_pipeline. L’accès aux connexions Airflow a été testé et refusé en HTTP 403.

Le mot de passe viewer est généré localement avant activation du compte, sans impression dans les journaux. Les configurations du dashboard sont dans .local/monitoring, en 600 sous répertoire privé. Les jetons API sont générés en mémoire et ne sont ni persistés ni affichés. Les erreurs d’API ou SQL deviennent des messages génériques, jamais les exceptions ou paramètres de connexion bruts.

Aucun texte brut de message ETL, contenu de tâche ou configuration de DAG n’est affiché. Les tableaux d’erreurs indiquent date, étape et statut. Les volumes n’exposent aucune ligne client ou vente. Le serveur écoute exclusivement 127.0.0.1.

## Interface et gestion des absences

Une page regroupe six KPI et trois onglets : historique des traitements, sauvegardes et DWH. Les tableaux et graphiques réutilisent les seules mesures réelles. Un bouton relance l’actualisation des sources ; aucun historique fictif n’est ajouté.

Les fichiers absents/vides, colonnes invalides, erreurs de lecture, échecs API et connexions SQL indisponibles sont signalés. Les lignes CSV structurellement mal formées sont ignorées avec avertissement. Une mesure impossible affiche Non mesurable, jamais zéro ou 100 % par défaut. Les volumes SQL indisponibles n’affichent pas de valeurs de remplacement. Un indicateur d’état courant repose sur le dernier succès connu du journal, pas sur une disponibilité supposée du service.

## Actions en cas de non-respect

- Pipeline failed ou durée excessive : examiner l’exécution et ses tentatives dans Airflow, puis le journal de l’étape ; reprendre le lot en attente sans réinitialiser les snapshots.
- Rejets trop nombreux : contrôler les motifs des rejets locaux et la qualité du lot, sans modifier les CSV originaux.
- Délai de lot dépassé : vérifier les services et l’étape bloquée, puis reprendre la chaîne.
- Sauvegarde trop ancienne : vérifier cron et PostgreSQL, exécuter une sauvegarde et contrôler son archive avant de considérer l’incident résolu.
- Mesure indisponible : rétablir sa source ou collecter les événements futurs ; ne pas compléter artificiellement les données historiques.

## Démarrage, arrêt et consultation

Depuis la racine du dépôt WSL :

```bash
scripts/novashop monitoring-setup
# Au premier ajout du viewer, redémarrer les seuls composants Airflow NovaShop :
scripts/novashop airflow-stop
scripts/novashop airflow-start
scripts/novashop dashboard-start
scripts/novashop dashboard-test
scripts/novashop dashboard-stop
```

Adresse : http://127.0.0.1:8501. Pour changer le port, arrêter le dashboard puis lancer `scripts/novashop dashboard-start --port 8502`.

Pour consulter les indicateurs, ouvrir l’adresse locale, choisir la période, cliquer Actualiser et consulter les trois onglets. Les âges affichés changent naturellement avec le temps. Le rendu conserve les preuves documentaires et tests existants ; aucune capture du dashboard n’est requise.

## Validation réalisée

Lors de la validation initiale de la supervision : 140 tests Python et 37 tests dbt réussis. Streamlit a été démarré réellement sur 127.0.0.1:8501, avec interface et endpoint de santé HTTP 200. AppTest a exécuté le script sur les sources réelles, les trois périodes et le bouton Actualiser sans exception. L’arrêt ciblé puis le redémarrage sont vérifiés.

Les volumes et empreintes OLTP/OLAP restent identiques aux preuves de l’étape 5. Les valeurs d’authentification restent locales ; les contrôles Git et Gitleaks ne signalent aucune alerte.

Mesure de référence sur 30 jours, actualisée le 2026-12-04T08:35:05.651453+00:00 :

| SLI | Valeur observée | Statut |
|---|---:|---|
| Réussite des pipelines | 100.00 % | Conforme |
| Durée maximale du pipeline | 41.47 s | Conforme |
| Rejets ETL | 0.00 % | Conforme |
| Délai maximal après détection | Non mesurable | Non mesurable |
| Âge sauvegarde complète | 0.38 h | Conforme |
| Âge sauvegarde partielle | 0.32 h | Conforme |

Le taux repose sur 2 exécutions réussies, 0 échouées et 5 ignorées ; ces dernières sont exclues du dénominateur. Les âges de sauvegarde sont des mesures à cet instant et continuent d’évoluer. Le délai des nouveaux lots reste non mesurable faute de nouvelle détection horodatée.
