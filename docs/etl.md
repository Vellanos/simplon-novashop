# Fonctionnement des deux ETL

## CSV vers OLTP

La lecture UTF-8/virgule conserve les valeurs textuelles, notamment téléphone et code postal. Les en-têtes et leur ordre doivent correspondre au contrat. Le chargement suit catégories → clients → produits → ventes. Un fichier obligatoire absent ou de structure invalide bloque l’exécution ; ventes.csv peut manquer uniquement au lot 1.

Les noms/prénoms sont débarrassés des espaces superflus, puis le nom est mis en majuscules et le prénom avec initiale majuscule. L’email passe en minuscules et doit respecter le contrôle syntaxique simple ; aucune vérification de délivrabilité n’est effectuée. Le code postal garde ses zéros et doit contenir exactement cinq chiffres. Un téléphone vide devient NULL. La naissance est une date ; updated_at est conservé comme horodatage source sans fuseau.

Les identifiants et quantités sont des entiers strictement positifs. Le prix est strictement positif, les montants utilisent Decimal avec deux décimales. Une vente exige une date valide non future, un client et produit existants, et un montant égal à quantité × prix courant à une tolérance absolue de 0,01.

Les lignes invalides sont rejetées individuellement avant dédoublonnage des lignes valides. Une clé dupliquée conserve le updated_at le plus récent ; à égalité, la dernière position du fichier gagne. Pour les ventes sans updated_at, la dernière position est retenue. Les doublons éliminés sont comptés séparément des invalides.

Clients, catégories et produits sont insérés ou mis à jour si les valeurs diffèrent, y compris updated_at. Les lignes inchangées gardent date_traitement. Une vente valide déjà présente n’est jamais mise à jour : insertion seule avec conflit ignoré. Aucun élément absent du lot n’est supprimé. Les requêtes sont paramétrées, les noms de table provenant de la liste fermée du pipeline.

Une transaction est validée par fichier. Une erreur technique annule le fichier courant et remonte un code non nul ; les fichiers antérieurs réussis restent validés. La reprise utilise l’idempotence. Les rejets JSONL conservent les valeurs source et un motif, avec lot/fichier/exécution ; les noms uniques empêchent l’écrasement d’une exécution antérieure.

## OLTP vers OLAP

Le transfert lit les quatre tables depuis PostgreSQL dans un snapshot REPEATABLE READ, READ ONLY. Une transaction cible rafraîchit staging et compare les effectifs. Les types et valeurs, notamment NULL, Decimal et timestamps, sont préservés. Ni snapshots ni marts ne sont tronqués par cette opération.

La chaîne complète poursuit par snapshots → modèles → tests dbt. Les [stratégies analytiques](modele_olap.md) déterminent les versions natives et le rattachement des faits. Les commandes et conditions de reprise sont dans le [guide](guide_exploitation.md).

## Journaux et commandes

```bash
scripts/novashop etl-test
scripts/novashop warehouse-test
```

Ces commandes exécutent des tests avec bases/fichiers isolés. Les commandes opérationnelles et leurs précautions sont dans le guide ; elles ne doivent pas être mélangées aux scénarios artificiels.

Le journal commun est logs/etl_log.csv. Colonnes : date_traitement, pipeline, etape, fichier_entree, cible, heure_debut, heure_fin, duree_s, lignes_traitees, lignes_rejetees, statut et message. Les heures sont UTC, les durées en secondes. lignes_traitees représente les lignes lues ; lignes_rejetees les invalides, pas les doublons. Les autres compteurs sont dans le message.

Les statuts sont ok, skip et error. Hors Airflow, les identifiants historiques sont novashop_csv_oltp et novashop_oltp_olap ; sous Airflow, dag_id/task_id réels sont transmis par environnement, avec run et tentative. fichier_entree contient un chemin relatif pour un CSV, une relation pour PostgreSQL. Les détails complémentaires figurent dans [orchestration.md](orchestration.md). Aucun secret ou message brut de connexion n’est journalisé.
