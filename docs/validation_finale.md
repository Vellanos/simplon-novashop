# Validation finale NovaShop

## Périmètre et preuves

La dernière suite globale validée comporte **146 tests Python et 37 tests dbt réussis**. Les 32 tests de permissions authentifiées font partie des preuves disponibles. Cette suite n’a pas été relancée pour la finalisation documentaire. Les contrôles de clôture portent sur les fichiers, les connexions réelles, les permissions, les services, les données, l’historique et les archives existantes. Aucun lot n’est rechargé et aucun full-refresh n’est utilisé.

| Exigence | Statut | Preuve disponible |
|---|---|---|
| Ingestion, nettoyage, validation, dédoublonnage et rejets CSV | validé | src/etl.py ; tests/test_etl.py ; docs/etl.md ; sept empreintes sources conservées |
| Modèle PostgreSQL OLTP | validé | sql/01_oltp.sql ; docs/modele_oltp.md ; contraintes et transactions testées |
| Transfert PostgreSQL OLTP → OLAP | validé | src/warehouse.py ; tests/test_warehouse.py ; égalité staging et snapshot de lecture cohérent |
| Flocon et relations | validé | docs/modele_olap.md ; cinq modèles ; tests de relations dbt |
| Clients/produits SCD2, catégorie SCD1 | validé | docs/validation_historisation.md ; 595/95 versions ; 45/10 historiques ; libellé catégorie courant |
| Faits incrémentaux | validé | dbt/models/fct_ventes.sql ; 5 000 identifiants uniques ; anciens faits immuables |
| Idempotence et conservation de l’historique | validé | Preuves lot 1, lot 2 et relance ; clés, dates et empreintes conservées |
| Airflow et planification | validé | airflow/dags/novashop_pipeline.py ; DAG quotidien 8 h Europe/Paris ; exécutions réelles success, skip et failed contrôlé |
| Journalisation | validé | Journal ETL de 12 colonnes ; journaux opérationnels et démonstration séparés ; preuves de statuts jointes |
| Alertes Slack | test manuel déclaré ; limite documentaire acceptée | Callback commun et HTTP simulé testés automatiquement ; réception confirmée par le porteur du projet, sans capture jointe ni observation directe pendant la clôture |
| Rôles et restrictions | validé | 32 tests authentifiés ; captures 01_roles.png et 02_restrictions.png ; droits actuels revérifiés |
| Sauvegardes complète/partielle et pgpass | validé | Deux dumps custom livrés, manifestes, SHA-256, lecture pg_restore et comparaison à l’état métier |
| Cron et restauration | validé | Deux horaires installés ; sonde cron réelle et restaurations intégrales déjà vérifiées ; capture 03_sauvegardes.png |
| SLA, SLI, SLO et Streamlit | validé avec limite de mesure acceptée | docs/sla.md ; six indicateurs ; tests UI et serveur disponible ; délai nouveaux lots Non mesurable |
| RGPD pédagogique | documenté | docs/rgpd.md : registre, droits, historique, conservation, incident et prévention de réintroduction ; aucune certification revendiquée |
| Maintenance priorisée | documenté | docs/maintenance.md : P1/P2/P3, responsabilités et procédures normales d’exploitation |
| Documentation par cas d’usage et évolution des sources | validé | docs/guide_exploitation.md ; docs/evolution_sources.md ; tests de contrat sur fichiers isolés |
| Dictionnaires, métadonnées et lineage | validé | Dictionnaires OLTP/OLAP ; quatre sources, deux snapshots et cinq modèles documentés ; lineage HTML autonome et résultats dbt joints |
| Versionnement et reprise | validé | Dépôt SSH GitHub ; trois environnements uv verrouillés ; hook Gitleaks ; procédures et tests de première installation |

## Derniers contrôles ciblés

Contrôle exécuté à 2026-12-04T10:16:15.088862+00:00 : les sept CSV sont identiques à leurs empreintes originales. Les quatre tables OLTP et onze relations OLAP sont intégralement identiques aux preuves de la validation globale, y compris les clés, métadonnées et dates de validité. Les connexions techniques et dbt debug réussissent ; les services Airflow, PostgreSQL, Streamlit et cron sont accessibles. Les refus analyst ont été vérifiés avec une connexion réelle et une instruction sans ligne modifiée, annulée après refus.

| État final | Volume |
|---|---:|
| OLTP et staging : clients / catégories / produits / ventes | 550 / 9 / 85 / 5 000 |
| Versions clients : courantes / historiques | 550 / 45, soit 595 |
| Versions produits : courantes / historiques | 85 / 10, soit 95 |
| Catégories / dates / faits | 9 / 655 / 5 000 |
| Montant total OLTP = OLAP | 746503,79 |
| Faits orphelins | 0 |

Les deux dumps joints sont lisibles, leurs empreintes correspondent exactement aux fichiers livrés et leur contenu correspond à l’état métier. Les rapports de restauration existants attestent l’égalité intégrale et la suppression des seules bases temporaires. La capture des sauvegardes illustre une exécution ultérieure ; elle ne remplace pas ces rapports.

Les contrôles locaux de secrets couvrent l’arbre publiable, l’index, l’historique accessible, les documents de rendu, les journaux et le SQL extrait des dumps. Les trois PNG sont contrôlés visuellement et conservés sans retouche. Le manifeste du rendu et le contrôle CRC de l’archive permettent de vérifier les fichiers remis. Les secrets, profils, environnements, caches et consignes locales restent hors Git et hors rendu.

## Complétude et limites acceptées

Aucun travail essentiel inachevé n’est identifié dans le périmètre du brief. Les exemples sensibles vides sont des modèles de configuration légitimes ; les opérations de maintenance, RGPD de production et adaptation de sources sont des procédures proposées, pas des corrections encore à développer. Aucune installation intégrale sur une autre machine n’est présentée comme exécutée.

La réception Slack repose sur un test manuel déclaré par le porteur du projet. Elle n’a pas été observée directement pendant les contrôles automatisés ; aucune capture, date, exécution ou trace n’est inventée. L’absence de capture est une limite acceptée du rendu, pas une fonctionnalité manquante.

Le délai de traitement des nouveaux lots reste Non mesurable tant qu’aucun historique suffisant n’est disponible. La collecte est prévue pour les prochains lots. Aucune mesure n’a été générée artificiellement.

Le rendu comporte les six dossiers, leur README et les trois captures retenues. Les preuves existantes suffisent pour Airflow, le dashboard, le lineage, l’historisation, les tests et la restauration. Le dépôt GitHub et NovaShop_Livrables_Simplon.zip constituent le rendu final. Seul leur dépôt sur la plateforme de formation reste à effectuer.
