# Démonstration et preuves du rendu NovaShop

## Trois captures retenues

Les captures fournies proviennent d’exécutions réelles. Leurs octets ont été conservés à l’identique ; leur lisibilité, leur structure PNG, leur intégrité et l’absence de secret visible ont été contrôlées.

| Capture locale dans livrables/ | Contenu observé |
|---|---|
| 05_roles_restrictions_alertes/01_roles.png | Rôles engineer/analyst, comptes fictifs, héritages et permissions de connexion/schéma. |
| 05_roles_restrictions_alertes/02_restrictions.png | Lecture analyst autorisée sur 5 000 ventes ; écriture et connexion OLTP refusées ; opérations engineer annulées. |
| 02_sauvegardes/03_sauvegardes.png | Deux horaires cron, commandes, succès des sauvegardes complète/partielle et tailles des archives. |

La capture des sauvegardes montre une exécution ultérieure à la sélection des deux dumps restaurés et livrés. Les noms exacts et empreintes des fichiers joints figurent dans preuves_restauration.json et les fichiers SHA-256 du dossier de sauvegardes ; aucune image n’est modifiée pour les faire coïncider.

## Consultation reproductible

Depuis la racine du dépôt WSL, sur l’installation existante :

```bash
scripts/novashop roles-verify
scripts/novashop backup-cron show
scripts/novashop backup-status
scripts/novashop warehouse-verify
scripts/novashop history-verify
scripts/novashop airflow-cli dags list-runs novashop_pipeline
scripts/novashop airflow-cli dags list-runs novashop_error_demo
```

Ces commandes consultent l’état existant. Les procédures complètes sont dans le [guide d’exploitation](guide_exploitation.md). Ne jamais rejouer le lot 1 ni utiliser full-refresh sur les bases métier validées. Les preuves existantes de succès, skip et erreur restent dans les journaux distincts du rendu.

Le lineage autonome s’ouvre localement depuis livrables/06_dwh_lineage_historisation/lineage.html, sans réseau. Les résultats dbt, le modèle et la preuve d’historisation sont joints dans ce même dossier. Aucune nouvelle capture Airflow, dashboard, lineage, restauration ou tests n’est nécessaire.

## Limites acceptées

Le mécanisme Slack a été testé manuellement avec succès lors d’un échec Airflow, d’après la déclaration du porteur du projet. La réception n’a pas été observée directement pendant les contrôles automatisés de clôture. Aucune capture n’est jointe ; aucun identifiant, date ou journal n’est inventé pour ce test. Les traces antérieures non_configure restent des preuves de ces seuls essais antérieurs, sans contredire le test manuel déclaré.

Le délai de traitement d’un nouveau lot reste Non mesurable faute d’événements historiques suffisants. La collecte est prévue pour les prochains lots, sans mesure artificielle. Ces limites ne laissent aucune fonctionnalité essentielle à développer pour le périmètre pédagogique retenu.
