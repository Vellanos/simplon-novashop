# Sauvegardes automatisées et restauration

## Stratégie et compte de sauvegarde

Une archive custom pg_dump couvre toute la base novashop_olap ; une seconde sélectionne seulement snapshots. Ce schéma contient les versions SCD2 natives dbt, clés, dates de validité et anciennes valeurs nécessaires à l’historique. La sauvegarde partielle ne contient ni staging ni les modèles marts reconstruisibles.

Le compte dédié novashop_backup est LOGIN, non superutilisateur, sans CREATEDB, CREATEROLE, REPLICATION ou BYPASSRLS. Il n’hérite d’aucun rôle propriétaire : CONNECT OLAP, USAGE des schémas et SELECT sur tables/vues/séquences suffisent. Aucun accès à OLTP ou airflow_meta n’est attribué. Les défauts des créateurs réels couvrent les futurs objets OLAP. Un compte dédié évite d’utiliser les comptes ETL/dbt, qui disposent de droits d’écriture et de propriété.

`backup-setup` génère BACKUP_PASSWORD uniquement si nécessaire, sans rotation d’un compte existant ; la valeur reste dans .env local et le champ d’exemple est vide. Le fichier .local/backups/.pgpass est généré en 600, sous répertoire privé, et indiqué par PGPASSFILE. Les deux-points et antislashs sont échappés ; les retours à la ligne sont refusés. Aucun mot de passe n’apparaît dans les arguments des outils PostgreSQL. L’environnement natif est minimal et ne contient pas PGPASSWORD.

## Sauvegardes, validation et rétention

```bash
scripts/novashop backup-setup
scripts/novashop backup-full
scripts/novashop backup-partial
scripts/novashop backup-status
```

Les chemins sont calculés depuis le script et indépendants du répertoire courant. Les archives sont nommées novashop_olap_full_YYYYMMDD_HHMMSS.dump et novashop_olap_snapshots_YYYYMMDD_HHMMSS.dump, dans backups/full et backups/partial. Les noms utilisent Europe/Paris ; les heures du journal sont UTC avec fuseau explicite.

Un verrou unique non bloquant interdit les sauvegardes concurrentes. Chaque sauvegarde utilise un snapshot PostgreSQL exporté : les empreintes des données et pg_dump observent exactement le même état cohérent. Un fichier temporaire privé est validé par pg_restore --list avant publication par renommage. Une empreinte SHA-256 et un manifeste JSON associé décrivent types, nullabilité, volumes et empreintes des lignes. En cas d’échec, aucun fichier incomplet n’est publié comme archive valide ; le code de retour est non nul.

Après succès seulement, la rétention garde quatre sauvegardes full et sept snapshots. Elle ne considère que les noms stricts NovaShop, accompagnés d’un manifeste marqué réussi et d’une empreinte correcte. Les fichiers étrangers, non gérés ou liens symboliques sont préservés. Seuls les triplets dump/JSON/SHA-256 devenus trop anciens sont retirés.

## Cron installé et fuseau réel

```bash
scripts/novashop backup-cron install
scripts/novashop backup-cron show
scripts/novashop backup-cron remove
```

Le bloc utilisateur NovaShop contient :

- `0 2 * * 0` : sauvegarde complète, dimanche à 2 h ;
- `0 3 * * *` : sauvegarde snapshots, tous les jours à 3 h.

Le daemon cron est actif ; /etc/localtime et /etc/timezone désignent Europe/Paris. L’installation vérifie ce fuseau et refuse un fuseau de service contradictoire, sans modifier la configuration système. Le TZ explicite des commandes règle leur environnement ; le calendrier dépend du fuseau réel du daemon, pas d’une hypothèse sur CRON_TZ.

Les commandes cron contiennent des chemins absolus résolus à l’installation, un environnement explicite et aucun secret. Leur installation est idempotente et ne modifie que le bloc marqué simplon-novashop ; les autres entrées sont conservées. Les sorties techniques sont dans logs/backup_cron.log. Ne pas déplacer le dépôt sans réinstaller le bloc cron.

WSL, cron et PostgreSQL/Docker doivent fonctionner aux horaires prévus. Aucun rattrapage des tâches manquées n’est garanti. Les règles du daemon local s’appliquent aux changements d’heure ; aucun mécanisme de rattrapage supplémentaire n’est installé.

## Journalisation et indicateurs

logs/backup_log.csv est distinct du journal ETL. Colonnes : date_traitement, type_sauvegarde, base, schema, fichier, heure_debut, heure_fin, duree_s, taille_octets, statut et message. Les écritures sont verrouillées et les erreurs enregistrent uniquement leur classe, jamais une chaîne de connexion.

backup-status affiche les derniers succès, durées, tailles et taux de réussite par type. Les échecs contrôlés des tests restent dans des journaux temporaires isolés. Le dashboard Streamlit reprend ces données de sauvegarde selon les formules du [SLA](sla.md).

## Restaurations de contrôle

```bash
scripts/novashop restore-test backups/full/NOM_ARCHIVE.dump
scripts/novashop restore-test backups/partial/NOM_ARCHIVE.dump
```

La procédure refuse d’abord les archives illisibles ou les empreintes incohérentes. Elle crée ensuite une base novashop_restore suivie d’un identifiant aléatoire, y exécute pg_restore en transaction unique et avec arrêt sur erreur, puis compare les types, volumes et empreintes intégrales au manifeste pris dans le même snapshot source. La base temporaire est supprimée en fin de contrôle, y compris si la vérification échoue. Aucune option ne permet de choisir une base métier comme cible.

La restauration utilise l’administrateur existant uniquement pour créer et supprimer la base de contrôle. Son authentification pg_restore emploie un autre pgpass temporaire en 600, limité au nom exact de cette base et supprimé après utilisation. Les options --no-owner et --no-acl rendent les objets restaurés propriétaires de l’utilisateur de restauration et ne réappliquent pas les ACL archivées.

Il s’agit donc d’une validation de restauration des données et structures, pas d’une reconstruction des rôles et privilèges du serveur. pg_dump ne sauvegarde pas les rôles globaux ni leurs mots de passe. Pour un rétablissement de production, provisionner séparément les rôles avec les scripts SQL d’infrastructure et d’accès, puis décider explicitement de restaurer les propriétaires et ACL. Le dump custom conserve leurs informations ; elles sont volontairement ignorées dans ce test isolé.

Une sélection de schéma n’emporte pas automatiquement ses dépendances externes. Les deux snapshots actuels sont autonomes et leur restauration dans une base neuve a été vérifiée. Le transfert et les restaurations ne réinitialisent aucun snapshot métier.

## Tests et contrôles d’exploitation

```bash
scripts/novashop backup-test
scripts/novashop backup-cron probe
scripts/novashop backup-cron show
scripts/novashop backup-status
```

probe installe une entrée temporaire dédiée, attend un marqueur créé uniquement après une sauvegarde réellement déclenchée par cron, puis retire cette seule entrée. Le rapport est dans .local/backups/cron_probe_report.json. Un délai dépassé produit un échec, jamais une réussite supposée.

Les tests couvrent pgpass, permissions, environnement minimal, archives invalides, empreintes, verrou, rétention sur fichiers isolés et préservation de crontab. L’échec contrôlé appelle réellement pg_dump avec une option invalide ajoutée uniquement par le test, sans altérer la connexion ou les bases ; le fichier incomplet est supprimé et error est journalisé dans le répertoire temporaire de test.

Les résultats des restaurations sont conservés dans .local/backups/restore_report.json. Les archives et leurs contrôles restent hors Git et sont sélectionnés dans le rendu local. Leur contenu SQL est audité localement, sans être affiché ni transmis à un service externe. Le rendu contient une capture réelle de cron, des commandes et des sauvegardes réussies ; la restauration est étayée par ses rapports, sans capture supplémentaire.

## Résultats de validation

113 tests Python et 37 tests dbt réussis. Les deux restaurations sont intégralement identiques aux manifestes de leur snapshot source ; les bases temporaires ont été supprimées. Les 595 versions clients, 95 versions produits, 9 catégories, 655 dates et 5 000 faits sont conservés ; la somme reste 746503,79. Les empreintes OLTP et OLAP sont identiques aux preuves de l’étape 5.

Le compte de sauvegarde a été testé en connexion authentifiée : lecture réussie, écriture et CREATE refusés, connexion OLTP et airflow_meta refusée. Les cas d’archive invalide, d’option pg_dump invalide, de concurrence et de rétention ont été exécutés dans les tests. Les journaux d’erreur de ces tests restent isolés.

Une sauvegarde partielle a été réellement déclenchée par cron ; sa sonde et son marqueur ont été retirés. Installation, retrait ciblé et réinstallation ont été vérifiés sans duplication. Le bloc final comporte uniquement les deux horaires demandés.

Archives conservées et contrôlées :

- novashop_olap_full_20261204_091234.dump : 308289 octets ; archive lisible, empreinte SHA-256 vérifiée et audit local sans secret.

- novashop_olap_snapshots_20261204_091235.dump : 48951 octets ; archive lisible, empreinte SHA-256 vérifiée et audit local sans secret.

- novashop_olap_snapshots_20261204_091601.dump : 48954 octets ; archive lisible, empreinte SHA-256 vérifiée et audit local sans secret.
