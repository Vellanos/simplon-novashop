# RGPD : registre pédagogique et procédures

## Cadre et responsabilités

Les données commerciales NovaShop sont fictives. Ce document simule les obligations d’une entreprise responsable de traitement ; il ne constitue ni une certification de conformité ni un avis juridique. Aucun effacement ou anonymisation n’est appliqué aux données du projet.

Dans une mise en production, la direction NovaShop serait responsable de traitement ; un référent protection des données traiterait les demandes et arbitrages, et le responsable technique exécuterait les actions validées. Aucun DPO ou contrat de sous-traitance réel n’est déclaré ici. Les bases légales et durées ci-dessous sont des hypothèses à valider selon l’activité réelle.

## Cartographie des données

| Emplacement | Données pouvant identifier une personne dans une application réelle | Particularité |
|---|---|---|
| sources/lotN/clients.csv | Identifiant client, nom, prénom, email, téléphone, adresse, ville, code postal, naissance | Originaux immuables dans le projet ; copies fictives versionnées |
| Sources ventes et OLTP clients/ventes | Identité et coordonnées, achats liés à client_id, dates, quantités et montants | Une transaction d’achat peut identifier indirectement un client |
| staging.clients et staging.ventes | Copie des données OLTP, avec horodatages techniques | Le rafraîchissement n’est pas une anonymisation |
| snapshots.snap_clients et marts.dim_client | Valeurs actuelles et anciennes, notamment anciennes adresses et identités | Plusieurs versions par personne, clés de version et dates de validité |
| marts.fct_ventes | Achats reliés à client_sk et à une date | Pseudonymisés par une clé, pas anonymes tant que le lien reste possible |
| Produits et catégories | Catalogue, prix et classifications | Pas de donnée personnelle en soi ; les liaisons avec les achats restent à considérer |
| rejects/ | Lignes invalides d’origine, éventuellement avec toutes les coordonnées | À protéger autant que les sources, même si les lignes n’ont pas été chargées |
| Sauvegardes full et snapshots | Copies des données courantes et de l’historique SCD2 | Une donnée retirée du service actif peut subsister dans une archive |
| Journaux et métadonnées Airflow | Identifiants d’exécution, étapes, lots, horaires et statuts | Pas de valeurs client ni de secret attendus ; contrôler les ajouts futurs |
| Configurations locales | Comptes techniques, mots de passe et webhook éventuel | Secrets réels d’infrastructure, même si les données métier sont fictives |

Le dashboard affiche des volumes et mesures opérationnelles, sans fiche client. Le rôle analyst pédagogique peut néanmoins lire toutes les données OLAP autorisées, dont les coordonnées : une vue minimisée et des habilitations plus fines seraient à prévoir pour des analystes de production.

## Registre proposé des traitements

| Traitement | Finalité | Catégories / personnes | Base légale envisagée et hypothèse | Destinataires | Conservation proposée |
|---|---|---|---|---|---|
| Gestion clients et ventes OLTP | Exécuter les achats et gérer la relation client | Identité, contact, adresse, achats / clients | Exécution du contrat, art. 6.1.b, pour les données nécessaires ; les champs non nécessaires doivent être justifiés ou retirés | Personnel métier habilité, engineer ; sous-traitants identifiés si externalisation | Relation active, puis tri à clôture ; trois ans d’inactivité sont une hypothèse de revue, pas une durée légale universelle |
| Entrepôt et historisation | Produire des analyses commerciales et expliquer les changements | Coordonnées historiques et achats / clients | Intérêt légitime, art. 6.1.f, sous réserve d’une mise en balance documentée ; ne pas supposer que le contrat couvre toute analyse | Équipe analytique habilitée, engineer et analyst pédagogique | Trois ans d’historique nominatif proposés, puis anonymisation ou suppression selon nécessité validée |
| Contrôles de qualité et rejets | Corriger les erreurs et garantir l’intégrité | Données originales rejetées / clients | Base du traitement principal, avec minimisation des données de diagnostic | Responsable technique et référent métier | Rejets et copies de travail : trente jours après résolution/validation proposés |
| Supervision et sécurité | Détecter les pannes et incidents | Traces techniques, comptes et horaires / opérateurs et utilisateurs techniques | Intérêt légitime à sécuriser le service, art. 6.1.f, avec information des personnes concernées | Exploitant et responsable sécurité | Six mois de traces de sécurité proposés ; revoir leur nécessité avant prolongation |
| Sauvegarde et reprise | Restaurer le service après perte de données | Copies des catégories ci-dessus / mêmes personnes | Même finalité et bases que les traitements sauvegardés ; sécurisation de leur disponibilité | Personnel de reprise habilité | Mécanisme actuel : quatre full et sept partielles ; délais maximaux calendaires à définir en production |
| Archivage légal éventuel | Respecter une obligation applicable aux pièces conservées | Données strictement nécessaires / clients et parties aux transactions | Obligation légale, art. 6.1.c, seulement si le texte applicable et le périmètre des pièces sont identifiés | Personnel d’archivage habilité | Durée imposée par le texte à documenter ; ne pas l’appliquer indistinctement à tous les attributs ou snapshots |

La date de naissance n’est pas justifiée par une simple statistique de ventes : en production, vérifier sa nécessité ou préférer un indicateur agrégé approprié. Aucune prospection automatisée n’est mise en œuvre ; une éventuelle prospection nécessiterait sa propre analyse juridique et information.

Les sources fictives sont publiées sur GitHub pour la reproductibilité pédagogique. De véritables fichiers clients ne devraient pas être publiés dans ce dépôt public. L’historique Git, les forks et copies externes rendent une purge ultérieure difficile : prévenir cette publication est prioritaire.

## Mesures existantes et écarts de production

**Implémenté et vérifié :** comptes techniques séparés, engineer/analyst et droits testés ; PostgreSQL et interfaces exposés localement ; secrets ignorés et fichiers privés en 600 ; contrôles Git/Gitleaks ; transactions et contraintes ; journalisation sans secrets ; sauvegardes validées et restaurations temporaires ; suivi des lots et contrôles SCD2.

**Proposé, non implémenté :** notice d’information réelle, registre organisationnel signé, gestion des demandes de droits, minimisation des champs, vues analytiques limitées, calendrier de purge nominative, registre anti-réintroduction, chiffrement et gestion de clés adaptés à la production, analyse des sous-traitants/transferts et tests organisationnels d’incident. Les sauvegardes locales custom ne sont pas chiffrées par ce projet ; les permissions de fichier ne remplacent pas le chiffrement.

La rétention automatique ne concerne actuellement que les archives gérées. Aucune purge RGPD automatique des sources, tables, historiques, rejets ou journaux n’est installée. Les suppressions dbt ne sont pas activées ; aucun droit à l’effacement n’est réputé exécuté par une simple relance ETL.

## Accès aux données d’un client

Procédure proposée : réceptionner la demande par un canal contrôlé, vérifier l’identité de façon proportionnée, qualifier le droit demandé et identifier le périmètre. Répondre dans le délai de principe d’un mois prévu à l’article 12, en traitant les exceptions selon ce texte.

L’opérateur habilité recherche client_id dans les sources, OLTP, staging, toutes les versions snap_clients/dim_client et les ventes jointes sur client_sk. Vérifier également rejets et archives à l’aide de leur catalogue, sans transmettre un dump complet. Les commandes de connexion et rôles sont décrits dans [roles_et_permissions.md](roles_et_permissions.md).

Exemple de lecture dans psql OLAP, après définition du paramètre client_id avec `\set client_id` suivi de l’identifiant autorisé :

```sql
SELECT * FROM marts.dim_client WHERE client_id = :'client_id'::integer;
SELECT f.* FROM marts.fct_ventes f
JOIN marts.dim_client c USING (client_sk)
WHERE c.client_id = :'client_id'::integer;
```

L’extrait est remis uniquement à la personne autorisée, par un canal protégé, puis la copie de travail est supprimée selon la politique retenue. Ne pas envoyer de données client dans Slack ou une capture publique.

## Rectification

Procédure proposée : vérifier la valeur correcte avec le métier, corriger la source de référence autorisée et tester le changement en environnement isolé. Dans ce projet, les CSV originaux ne sont jamais réécrits : toute proposition de correction reste hors de l’exécution documentaire présente.

Distinguer une évolution réelle, qui crée normalement une nouvelle version SCD2, d’une information historiquement fausse nécessitant une rectification ciblée de toutes les copies concernées. L’ancienne adresse exacte à une époque donnée n’est pas nécessairement une erreur. Faire valider le traitement des anciennes versions par le référent protection des données, préserver les clés nécessaires aux relations et contrôler OLTP, staging, snapshots, dimensions, rejets et copies de travail.

## Effacement ou anonymisation

Procédure proposée : examiner le droit et ses exceptions, notamment une obligation légale de conservation. Ne pas supprimer automatiquement les pièces devant être conservées ; les limiter à l’archivage nécessaire et aux accès autorisés.

Une suppression OLTP ne suffit pas : snapshots et dimensions gardent les anciennes valeurs. Les clés étrangères limitent les suppressions directes et les faits sont immuables en exploitation normale. Une action RGPD exceptionnelle nécessiterait une migration validée et testée séparément, couvrant toutes les versions client et les liens concernés, sans suppression en cascade aveugle.

Si l’anonymisation est retenue, supprimer les attributs identifiants et possibilités raisonnables de réidentification, pas seulement remplacer le nom ou hacher client_id. Une clé liée à des tables identifiantes reste un pseudonyme. Le maintien d’agrégats non identifiants peut être envisagé après analyse. Aucun SQL d’effacement n’est exécuté ici.

## Tri, purge et sauvegardes

Procédure proposée : inventorier les jeux et dates de fin de finalité ; distinguer données actives, archives légales et données à supprimer ; faire approuver la liste de purge ; tester les effets sur relations, SCD2 et indicateurs ; exécuter de façon traçable avec contrôle des résultats. Les durées proposées ne sont pas des purges déjà appliquées.

Les quatre full hebdomadaires et sept partielles quotidiennes correspondent approximativement à plusieurs semaines et une semaine uniquement si les exécutions réussissent régulièrement. Le script ne supprime les anciennes archives qu’après un nouveau succès : une interruption peut donc prolonger la conservation. Une durée maximale réelle et un contrôle des archives oubliées doivent être définis avant production.

Documenter les archives contenant encore une personne concernée, restreindre leur accès et les faire expirer selon la politique validée. Ne pas modifier silencieusement une archive contrôlée. Si une restauration exceptionnelle devient nécessaire, restaurer d’abord en quarantaine et réappliquer les décisions de rectification/effacement avant remise en service.

## Prévenir la réintroduction

Mesure proposée : conserver hors des sauvegardes applicatives susceptibles d’être restaurées un registre minimal, protégé et daté des décisions d’effacement/opposition, avec un identifiant approprié et une durée justifiée. Il reste lui-même potentiellement personnel.

Avant une nouvelle ingestion ou remise en service d’une restauration, consulter ce registre, écarter ou anonymiser les enregistrements concernés et vérifier sources, staging, snapshots et dimensions. Le mécanisme de lots et leurs empreintes protège contre certains rejouements, mais ne constitue pas un registre d’effacement. Cette protection RGPD n’est pas automatisée dans l’ETL actuel ; une reprise de production doit rester bloquée tant que la procédure manuelle validée n’a pas été appliquée.

## Incident de sécurité

Procédure proposée : qualifier et dater l’incident, limiter l’exposition, préserver les preuves sans secrets, identifier données/copies/destinataires concernés et évaluer le risque. Documenter les violations et les décisions de notification. Une fuite de secret technique exige aussi son confinement et une rotation contrôlée après autorisation ; la disparition d’une valeur du dernier commit ne suffit pas à la retirer des anciennes copies.

Si la violation présente un risque pour les droits et libertés, notifier l’autorité compétente sans retard injustifié et, si possible, dans les 72 heures après en avoir pris connaissance. En cas de risque élevé, informer les personnes concernées sous réserve des exceptions applicables. Ne pas attendre la fin d’une analyse complète pour commencer une notification nécessaire. Dans cet exercice sur données fictives, aucune notification réelle n’est déclenchée.

## Références officielles

Consultées le 4 décembre 2026 ; les hypothèses du registre restent à valider pour une activité réelle.

- [RGPD — texte officiel, notamment articles 5, 6, 12, 15 à 19, 30, 32 à 34](https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX%3A32016R0679).
- [CNIL — registre des activités de traitement](https://www.cnil.fr/fr/RGPD-le-registre-des-activites-de-traitement).
- [CNIL — gérer les incidents et les violations](https://www.cnil.fr/fr/securite-gerer-les-incidents-et-les-violations).
