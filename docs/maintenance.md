# Plan de maintenance NovaShop

## Priorités et responsabilités

Ce plan décrit les opérations à réaliser, pas un historique d’interventions. Dans le projet individuel, une même personne peut tenir plusieurs responsabilités fonctionnelles ; les comptes techniques ne sont pas des responsables humains.

- **P1 — critique** : exposition d’un secret, analyst capable d’écrire, perte de données ou de versions SCD2, corruption suspectée. Suspendre les traitements affectés, contenir l’incident et prévenir le responsable fonctionnel sans attendre la prochaine planification. Préserver les preuves, ne pas forcer une réinitialisation.
- **P2 — importante** : lot bloqué, sauvegarde trop ancienne avec une archive antérieure encore disponible, SLO dépassé, lecture analyst rompue après reconstruction. Diagnostiquer dans la journée de fonctionnement et reprendre de façon contrôlée.
- **P3 — amélioration** : métadonnée manquante, dépendance à mettre à jour sans alerte de sécurité, documentation ou graphique à ajuster. Planifier, tester et versionner lors d’une maintenance prévue.

Il ne s’agit pas de délais contractuels garantis : le service local dépend du PC, de WSL, Docker et des composants applicatifs.

## Plan exploitable

Toutes les commandes partent de la racine du dépôt. Les interventions modifiant services, secrets, données ou versions doivent être décidées et tracées ; elles ne sont pas exécutées par la lecture de ce document.

| Opération | Fréquence proposée | Priorité habituelle | Responsable fonctionnel | Commande ou procédure | Résultat attendu |
|---|---|---|---|---|---|
| Vérifier DAG et exécutions | Chaque jour de service et après modification | P2 ; P1 si intégrité compromise | Exploitant | scripts/novashop airflow-check ; scripts/novashop airflow-cli dags list-runs novashop_pipeline | Aucun import en erreur ; exécutions expliquées |
| Examiner erreurs et rejets | Après chaque lot et chaque échec | P2 | Data engineer / référent métier | Interface Airflow ; journaux et fichiers décrits dans [le guide](guide_exploitation.md) | Cause identifiée ; lot en attente non validé tant que l’erreur persiste |
| Lire les six SLI/SLO | Chaque jour de service | P2 | Responsable du service | Dashboard local ; [formules SLA](sla.md) | Seuils et sources disponibles, écarts qualifiés |
| Contrôler sauvegardes et cron | Chaque jour de service | P2 ; P1 si aucune restauration exploitable | Exploitant | scripts/novashop backup-status ; scripts/novashop backup-cron show | Derniers succès compatibles avec les SLO, archives présentes |
| Tester restauration | Mensuellement et après changement de format, droits ou PostgreSQL | P2 | Responsable de reprise | scripts/novashop restore-test suivi du chemin d’une archive gérée | Égalité avec le manifeste et suppression de la seule base temporaire |
| Revoir rôles et accès | Mensuellement et à chaque changement d’habilitation | P2 ; P1 pour accès excessif | Responsable sécurité / administrateur | scripts/novashop roles-verify ; scripts/novashop roles-test | Refus attendus réels ; aucun objet de test restant |
| Contrôler secrets et Git | Avant chaque commit ; immédiatement après alerte | P1 en cas d’exposition | Responsable sécurité | python3 scripts/check_git.py --history ; hook sur index | Zéro valeur sensible dans les contenus publiables |
| Renouveler un secret | Exposition, changement de responsable ou échéance définie | P1 si compromis, sinon P3 | Administrateur / propriétaire du secret | Procédure ci-dessous, validation explicite | Nouvel accès testé, ancien secret invalidé après bascule |
| Mettre à jour dépendances | Revue mensuelle et après avis de sécurité | P3 ou P1/P2 selon risque | Mainteneur | Examiner les versions/contraintes, modifier le projet uv concerné et son lock en branche, tester | Versions épinglées compatibles ; aucun uv sync non contrôlé sur les trois environnements |
| Surveiller disque et croissance | Hebdomadaire et avant gros lot/restauration | P2 | Exploitant | df -h . /mnt/c ; du -sh backups logs rejects .local | Espace suffisant pour archive, restauration et croissance du disque WSL |
| Contrôler qualité et relations | Après chaque lot et changement de règle | P2 | Data engineer / référent métier | scripts/novashop dbt-test ; scripts/novashop history-verify | Tests et relations cohérents ; erreurs non masquées |
| Revoir conservation et demandes de droits | Mensuellement ; à chaque demande | P2 | Référent protection des données | [Procédures RGPD proposées](rgpd.md) | Décision documentée et périmètre complet, sans purge improvisée |
| Revoir documentation et lineage | À chaque évolution de schéma/commande | P3 | Mainteneur | scripts/novashop dbt-docs ; vérification des liens et métadonnées | Guide cohérent avec le code et l’état validé |

## Réponse aux écarts SLO

| Écart | Vérifications et action proposée |
|---|---|
| Réussite < 99 % | Examiner les DAG runs complets failed, pas seulement les tâches ; qualifier la cause et reprendre le lot via Airflow. Ne pas supprimer l’échec du journal pour augmenter le taux. |
| Durée > 300 s | Identifier attente, retry et nœud lent ; vérifier concurrence, ressources et volumes ; tester l’amélioration avant changement. Ne pas réduire artificiellement la durée mesurée. |
| Rejets > 1 % | Consulter les motifs locaux, vérifier le contrat source et les règles ; demander une correction au responsable de la source sans modifier les CSV originaux. |
| Lot > 24 h après détection | Vérifier le pending, l’étape bloquée et la disponibilité des services ; reprendre sans sauter le lot. Une mesure absente n’est pas assimilée à un délai respecté. |
| Full > 7 jours ou snapshots > 24 h | Vérifier cron, fuseau, disque, accès pgpass et PostgreSQL ; exécuter backup-full ou backup-partial puis contrôler l’archive. Ne pas considérer l’incident clos sur une simple tentative. |

## Renouvellement contrôlé des secrets

Inventorier les consommateurs avant toute rotation : .env, fichiers pgpass, profils générés, processus Airflow, configuration viewer et dashboard. Générer localement la nouvelle valeur, faire valider l’intervention, mettre à jour le rôle ou service concerné et ses fichiers privés, puis tester les connexions et flux qui en dépendent. Les commandes de setup préservent les secrets existants : les relancer ne réalise pas une rotation de mot de passe.

Après autorisation, redémarrer seulement les processus qui gardent l’ancienne configuration en mémoire. Réexécuter monitoring-setup si un secret analyst/viewer change ; backup-setup régénère le pgpass à partir du secret local, mais ne synchronise pas une rotation de rôle existant. Ne jamais afficher les valeurs. En cas d’exposition, traiter aussi historique Git, copies et accès conformément à [la sécurité Git](securite_git.md).

## Mises à jour et reprise

Les trois environnements uv restent indépendants. Une mise à jour Airflow nécessite des contraintes officielles correspondant à sa version et à Python ; dbt et ses adaptateurs doivent être résolus ensemble. Les tests à exécuter dépendent du composant modifié, avec restauration testée avant une migration PostgreSQL. Les migrations Airflow ne remplacent pas une sauvegarde préalable.

Ne jamais utiliser full-refresh sur l’entrepôt métier ni supprimer les volumes pour réparer une erreur. Les backups locaux ne garantissent pas une reprise après perte du PC : une copie hors machine, chiffrée et testée, reste une mesure de production proposée et non installée.

## Limites du rendu

La réception Slack est confirmée par un test manuel déclaré par le porteur du projet, sans capture jointe ni observation directe pendant les contrôles automatisés. Le délai des nouveaux lots reste non mesurable jusqu’à la collecte d’événements suffisants. Ces limites acceptées ne constituent pas des travaux de développement en attente ; les interventions de maintenance ci-dessus sont des procédures normales d’exploitation.

## Validation de la revue documentaire

33 tests ciblés réussis : création initiale des comptes locaux sans rotation, non-régression de la supervision et cinq cas d’évolution de structure/type CSV sur fichiers isolés. Les 37 tests dbt existants restent réussis après enrichissement des YAML. La suite globale antérieure n’est pas relancée pour les seuls changements rédactionnels.

La documentation et le catalogue dbt sont générés ; les colonnes, descriptions, types et dépendances des quatre sources, deux snapshots et cinq modèles sont contrôlés. Les commandes non destructives de vérification des connexions, rôles, sauvegardes, cron, DAG et historique sont exécutées. Les liens locaux et commandes citées sont contrôlés, ainsi que l’intégrité des sources et des bases. Aucune opération de maintenance proposée ni purge RGPD n’est exécutée pendant cette revue.
