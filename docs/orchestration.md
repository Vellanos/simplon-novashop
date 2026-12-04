# Orchestration Airflow et alertes

## DAG et planification

`novashop_pipeline` s’exécute chaque jour à 8 h Europe/Paris (`0 8 * * *`), avec catchup désactivé et max_active_runs=1. Les changements d’heure suivent ce fuseau. Chaque tâche dispose d’un retry après 30 secondes ; le callback d’échec définitif n’est pas appelé pour une simple mise en attente de retry.

Ordre : detect_lot → csv_to_oltp → oltp_to_staging → dbt_snapshots → dbt_models → dbt_tests → validate_lot. Les tâches réutilisent scripts/novashop et les exécutables des trois environnements dédiés. Aucun traitement métier n’est dupliqué dans le DAG. Les chemins sont calculés depuis les fichiers du projet, indépendamment du répertoire courant.

Les API DAG/task/Param/context/SkipException proviennent du SDK Airflow 3.4. Les contrôles structurels lisent le DAG via DagBag de dag_processing et les champs du calendrier SDK installé.

## Suivi et reprise des lots

`.local/orchestration/lots.json` conserve le dernier lot validé, les empreintes des CSV et un éventuel lot en attente. L’initialisation à 2 a été effectuée après comparaison des bases réelles avec les preuves de l’étape 5. Une initialisation ultérieure ne remet jamais le compteur à zéro.

La sélection parcourt les dossiers canoniques sources/lotN et choisit uniquement le numéro suivant. Un lot manquant entre deux numéros, un lot incomplet, une structure CSV invalide ou un contenu modifié depuis la sélection produit une erreur. Sans nouveau dossier, detect_lot est skipped, les autres tâches sont également skipped et le journal conserve le motif. Aucun troisième lot métier n’est créé.

Le suivi est écrit atomiquement, sous verrou de fichier, avec permissions restrictives. Après un échec intermédiaire, le lot en attente reste sélectionné ; une nouvelle exécution reprend ce même lot. Les ETL idempotents permettent également de relancer une tâche échouée dans Airflow. Le suivi n’avance qu’après tests dbt réussis, égalité OLTP/staging, contrôle des versions courantes et correspondance des faits. Les empreintes source sont revérifiées à la fin.

La relance manuelle accepte uniquement le dernier lot validé. Un ancien lot et une relance d’un lot antérieur à un lot déjà en attente sont refusés. Les commandes CSV directes protègent aussi contre un numéro inférieur au dernier lot validé. Les fonctions Python restent utilisables sur des bases isolées pour les tests.

Les commandes manuelles ETL/dbt hors DAG ne mettent pas automatiquement le suivi à jour. Elles ne doivent pas être exécutées en concurrence avec Airflow ; max_active_runs protège les exécutions du DAG, pas des commandes lancées indépendamment. Il n’existe pas de transaction distribuée englobant OLTP, staging et snapshots : la reprise s’appuie sur les étapes idempotentes, les empreintes et le lot en attente.

## Commandes d’exploitation

Depuis la racine du dépôt WSL :

```bash
scripts/novashop lot-init
scripts/novashop airflow-start
scripts/novashop airflow-check
scripts/novashop airflow-cli dags list-import-errors
scripts/novashop airflow-cli dags unpause novashop_pipeline
scripts/novashop airflow-cli dags trigger novashop_pipeline
scripts/novashop airflow-cli dags trigger novashop_pipeline --conf '{"replay_lot":2}'
scripts/novashop airflow-cli dags list-runs novashop_pipeline
scripts/novashop warehouse-verify
```

La valeur replay_lot doit être égale au dernier lot effectivement validé si d’autres lots sont ajoutés ultérieurement. Les commandes trigger génèrent des identifiants d’exécution uniques lorsqu’aucun run-id n’est fourni. L’interface est sur http://127.0.0.1:8081.

Windows, WSL, Docker, PostgreSQL, API server, scheduler et DAG processor doivent fonctionner pour les exécutions planifiées. Les tâches manquées pendant l’arrêt ne sont pas rattrapées automatiquement. Aucun nouveau service système n’est installé.

## Journalisation

Les douze colonnes du journal existant sont inchangées. Sous Airflow, pipeline et etape reprennent exactement dag_id et task_id, transmis aux sous-processus. Le message ajoute dag_run, tentative et lot lorsque disponible. Les en-têtes et écritures CSV sont protégés par verrou.

Les ETL conservent une ligne par fichier ou relation et par étape traitée ; dbt conserve les détails de chaque modèle, capture et test sous l’identifiant réel de la tâche qui les appelle. Les commandes ne rajoutent pas de ligne d’erreur si l’ETL a déjà journalisé l’échec pour la même exécution et tentative. Une erreur de lancement ou une commande échouée sans trace est journalisée par le DAG puis propagée.

Exemples réellement exécutés : detect_lot skip sans nouveau lot ; csv_to_oltp ok pour les fichiers du lot 2 ; controlled_failure error dans le journal isolé de démonstration. La notification possède une trace distincte vers slack.notification. Les tests utilisent uniquement leurs fichiers temporaires ; la démonstration utilise logs/airflow_demo/etl_log.csv.

## Slack

Le callback on_failure_callback utilise urllib.request, sans fournisseur Slack supplémentaire. Le message contient pipeline, étape, heure Europe/Paris, lot si disponible et classe d’erreur. Le texte brut des exceptions, les URL de connexion, valeurs métier et secrets ne sont jamais incorporés. Une erreur d’envoi est absorbée et ne remplace jamais l’échec initial.

Les tests automatisés valident le callback et les échanges HTTP simulés. Le porteur du projet déclare avoir testé manuellement avec succès la notification lors d’un échec Airflow et confirmé sa réception. Cette réception n’a pas été observée directement pendant les contrôles automatisés de clôture. Aucune capture Slack n’est jointe : cette limite documentaire est acceptée pour le rendu. Aucun horaire ni identifiant d’exécution n’est attribué à ce test manuel.

Sur une nouvelle installation, la configuration reste locale :

1. Ouvrir https://api.slack.com/apps et créer une application dans l’espace de travail autorisé.
2. Activer Incoming Webhooks, puis Add New Webhook to Workspace et choisir le canal.
3. Reporter la valeur uniquement dans SLACK_WEBHOOK_URL du fichier local .env, jamais dans le terminal partagé, Git ou un journal. .env.example conserve ce champ vide.
4. Conserver .env en permissions 600, puis redémarrer les composants NovaShop pour qu’ils héritent de la configuration : scripts/novashop airflow-stop puis scripts/novashop airflow-start.
5. Rejouer la démonstration et vérifier la réception dans le canal. Une réponse HTTP favorable seule ne vaut pas vérification de réception.

Procédure officielle : https://docs.slack.dev/messaging/sending-messages-using-incoming-webhooks/.

## Démonstration d’échec sans modification métier

```bash
scripts/novashop airflow-cli dags unpause novashop_error_demo
scripts/novashop airflow-demo
scripts/novashop airflow-cli dags list-runs novashop_error_demo
```

La tâche controlled_failure échoue volontairement, sans retry, sans connexion PostgreSQL ni lecture/écriture des CSV. Elle écrit error dans logs/airflow_demo/etl_log.csv et déclenche exactement le même callback que le DAG principal. Sans webhook configuré, la notification est notée non_configure. Les traces jointes de la démonstration automatisée conservent cet état réel ; elles ne constituent pas une preuve de réception du test manuel déclaré.

## Tests et intégrité

Les dossiers de lots futurs sont créés uniquement dans des répertoires temporaires. Les tests couvrent ordre numérique, trous, incomplets, anciens lots, relance du dernier, empreintes modifiées, échec sans validation et reprise, identifiants du journal et HTTP Slack simulé. Les tests métier existants continuent d’utiliser leurs bases temporaires isolées.

Les exécutions réelles de référence sont step6_no_new_lot (skip propre), step6_replay_lot2 (sept tâches réussies) et step6_controlled_failure (failed attendu). Les volumes, clés, dates et faits sont comparés aux preuves de l’étape 5 après ces exécutions.

## Résultats de validation

Lors de la validation initiale de l’orchestration : 72 tests Python et 37 tests dbt réussis. L’import des deux DAG, les sept dépendances, le fuseau, le calendrier, catchup, max_active_runs et la politique de retry sont contrôlés avec l’environnement Airflow dédié. Les trois exécutions réelles ont été constatées dans les métadonnées Airflow : absence de lot success avec tâches skipped ; relance lot 2 success ; démonstration failed attendu. Le callback a enregistré non_configure sans envoi réseau réel.

Après ces exécutions, les empreintes des quatre tables OLTP et des onze relations OLAP sont identiques aux preuves de l’étape 5. Les 595 versions clients, 95 versions produits, 9 catégories, 655 dates et 5 000 faits sont conservés. Le suivi reste au lot 2, sans lot en attente. Les journaux ont les douze colonnes attendues et les véritables identifiants de DAG/tâches.
