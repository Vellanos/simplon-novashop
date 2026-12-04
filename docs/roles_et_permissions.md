# Rôles et permissions PostgreSQL

## Comptes et périmètre

Les groupes `engineer` et `analyst` sont NOLOGIN. Les comptes nominatifs de démonstration `nova_demo_alice` et `nova_demo_bob` sont des identités fictives, respectivement membres d’engineer et d’analyst. Les utilisateurs héritent des permissions ; aucun mot de passe n’est affecté aux groupes.

Les mots de passe de démonstration sont générés localement dans .env, protégé en 600 et ignoré. ENGINEER_PASSWORD et ANALYST_PASSWORD restent vides dans .env.example. La configuration ne renouvelle pas un mot de passe existant. Si les secrets locaux d’un compte déjà présent manquent, elle s’arrête plutôt que de remplacer silencieusement les identifiants.

| Compte ou groupe | OLTP | OLAP | airflow_meta | Administration du cluster |
|---|---|---|---|---|
| nova_demo_alice → engineer | Connexion, lecture, DML, création et DDL métier | Même accès sur public, staging, snapshots, marts | Refusée | Aucune |
| nova_demo_bob → analyst | Connexion refusée | Lecture des tables/vues et SELECT sur séquences | Refusée | Aucune |
| novashop_etl | Propriétaire métier existant | Propriétaire staging, accès technique existant | Refusée | Aucune |
| novashop_dbt | Refusée | Propriétaire dbt existant, lecture staging | Refusée | Aucune |
| novashop_airflow | Refusée | Refusée | Métadonnées Airflow | Aucune |
| Administrateur local | Initialisation et gestion des ACL | Initialisation et gestion des ACL | Administration | Compte réservé à l’administration |

## Propriétaires et héritage

Les objets existants gardent leurs propriétaires : novashop_etl pour les tables OLTP et staging ; novashop_dbt pour snapshots et marts. GRANT ALL sur une table ne donne pas ALTER/DROP à lui seul. Engineer hérite donc des deux rôles propriétaires, avec INHERIT TRUE, SET FALSE et ADMIN FALSE. Les opérations structurelles sont autorisées par l’appartenance au propriétaire, sans réattribution des objets et sans SET ROLE vers les comptes techniques.

Engineer est un rôle de confiance pour administrer les objets métier. Comme les comptes techniques possèdent déjà les bases métier, il hérite aussi de leurs droits locaux de propriétaire de base, dont CREATE de schémas et TEMP. Il ne dispose pas des attributs globaux SUPERUSER, CREATEDB, CREATEROLE, REPLICATION ou BYPASSRLS, ni d’appartenance au compte Airflow. Cette solution réutilise les propriétaires existants et préserve le fonctionnement des ETL/dbt.

Les utilisateurs de démonstration ont INHERIT TRUE et SET TRUE vers leur seul groupe, sans ADMIN OPTION. Pour créer des objets partagés entre ingénieurs, utiliser SET ROLE engineer ; les objets créés directement par nova_demo_alice sont également couverts par les privilèges par défaut de lecture analyst.

Analyst ne possède aucun objet métier et n’appartient à aucun rôle propriétaire. Il ne peut prendre engineer, novashop_etl ou novashop_dbt, ni augmenter ses attributs ou s’accorder une appartenance privilégiée.

## Bases, schémas et PUBLIC

CONNECT, CREATE et TEMP implicites sont retirés à PUBLIC dans les trois bases NovaShop. Les ACL techniques sont conservées. Engineer obtient CONNECT sur les deux bases métier ; analyst uniquement sur OLAP. Aucun des comptes de démonstration ne reçoit CONNECT sur airflow_meta.

PUBLIC n’a aucun accès aux schémas métier. Analyst reçoit USAGE sans CREATE sur les schémas OLAP. Il n’a pas TEMP et ne peut créer de table temporaire ni de nouveau schéma. Engineer reçoit USAGE et CREATE sur les schémas métier concernés.

Analyst possède SELECT sur les séquences, sans USAGE ni UPDATE : il peut observer last_value mais nextval et setval sont refusés. Les fonctions futures créées par les rôles métier n’accordent pas EXECUTE à PUBLIC par défaut dans OLAP.

## Futurs objets et reconstruction dbt

ALTER DEFAULT PRIVILEGES est configuré pour les rôles qui créent réellement les objets : novashop_etl, novashop_dbt, engineer et nova_demo_alice dans OLAP. Les défauts ne sont pas hérités du groupe au moment de CREATE ; chaque créateur est donc couvert explicitement.

Les nouvelles tables et vues accordent SELECT à analyst ; les nouvelles séquences SELECT seulement ; les nouveaux schémas USAGE. Ces réglages sont locaux à la base OLAP et ne donnent aucun accès à OLTP ou aux métadonnées Airflow. Les droits engineer sont également accordés sur les tables et séquences futures ; son héritage des propriétaires techniques assure ALTER/DROP des futurs objets techniques.

Les reconstructions normales dbt créent des relations possédées par novashop_dbt, auxquelles les défauts sont appliqués. La lecture analyst a été retestée après une relance Airflow réelle comprenant ETL 1, transfert, snapshots, modèles et tests. Aucun full-refresh ni réinitialisation de snapshot n’est effectué.

## Configuration et tests

Depuis la racine du dépôt WSL :

```bash
scripts/novashop roles-setup
scripts/novashop roles-test
scripts/novashop roles-verify
scripts/novashop roles-demo
```

La configuration utilise sql/06_access_roles.sql, sql/07_oltp_permissions.sql et sql/08_olap_permissions.sql. Elle nécessite le compte administrateur local et s’applique sans suppression de données. Le script ne touche qu’aux rôles et bases NovaShop ciblés. La vérification SQL est dans sql/verify_roles.sql.

Les tests utilisent des connexions TCP réellement authentifiées sous chaque utilisateur. Les changements sur objets métier sont exécutés dans des transactions annulées. Les tables, vues et séquences destinées à tester les permissions futures sont créées avec des noms uniques, puis supprimées par leur créateur. Le test de nouveau schéma utilise uniquement son schéma dédié. Aucun objet ou jeu de données de test ne subsiste.

## Résultats réellement obtenus

Ces résultats proviennent de la validation des rôles. Ils constituent une preuve historique ; le README présente le socle global ultérieur et les contrôles ciblés des évolutions.

- 32 tests de permissions réussis : connexions, SELECT, DML, CREATE/ALTER/DROP, propriété héritée, séquences, schémas futurs, refus analyst, rôle NOLOGIN, héritage et absence de privilèges globaux.
- 104 tests Python de non-régression réussis ; les 37 tests dbt sont réexécutés sur l’entrepôt réel.
- Les refus SQL analyst sont des InsufficientPrivilege, SQLSTATE 42501, sur des objets existants et des instructions valides.
- Les refus CONNECT au démarrage sont signalés par libpq comme OperationalError, parfois sans SQLSTATE. Les tests vérifient explicitement le diagnostic serveur permission denied for database / CONNECT privilege, et non une erreur d’authentification.
- Configurations rejouées sans changement des mots de passe et sans perte de données.
- Connexions des trois comptes techniques et dbt debug réussis. La relance réelle step7_permission_replay comporte sept tâches Airflow success ; les composants restent healthy.
- Lecture analyst après reconstruction : 595 clients historisés, 95 produits historisés, 9 catégories, 655 dates et 5 000 faits.
- Les empreintes des quatre tables OLTP et onze relations OLAP sont identiques aux preuves de l’étape 5. Le montant total reste exactement 746503,79.

## Démonstration reproductible des permissions

`roles-demo` affiche successivement les rôles, appartenances, ACL et défauts ; une lecture OLAP réussie sous analyst ; une écriture analyst refusée ; une connexion OLTP refusée ; puis les opérations engineer dans des transactions annulées.

Pour effectuer les manipulations séparément dans psql :

```bash
scripts/novashop role-psql --role analyst --database novashop_olap
```

```sql
SELECT session_user, current_user;
SELECT count(*) FROM marts.fct_ventes;
UPDATE marts.dim_categorie SET libelle=libelle WHERE false;
```

La dernière instruction doit être refusée. Elle ne modifie aucune ligne même si une erreur de configuration était introduite.

```bash
scripts/novashop role-psql --role analyst --database novashop_oltp
scripts/novashop role-psql --role engineer --database novashop_olap
```

La première connexion doit être refusée. Pour engineer, roles-demo et roles-test fournissent les contrôles DDL/DML non destructifs. Les mots de passe sont transmis localement à psql via son environnement, jamais comme arguments ni dans les sorties. Aucun mot de passe ne doit être copié dans une capture.
