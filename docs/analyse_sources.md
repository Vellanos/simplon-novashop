# Analyse des sources NovaShop

## Méthode et intégrité

Les sept CSV ont été copiés sans transformation. Le dossier extrait et les membres correspondants de `lots_1_et_2.zip` sont identiques octet par octet. Les empreintes SHA-256 sont conservées dans `integrite_sources.json` et revérifiées à chaque analyse.

La comparaison se fait en mémoire : Unicode NFC, espaces normalisés, casse neutralisée des champs textuels et emails, séparateurs de téléphone neutralisés et décimaux comparés numériquement. Les accents et les zéros initiaux des codes postaux sont conservés. Les sources ne sont jamais réécrites. `updated_at` est exclu des attributs métier.

## Volumes et formats

| Source | Lignes | Clés uniques | Doublons exacts excédentaires | Doublons de clés excédentaires |
|---|---:|---:|---:|---:|
| lot1/clients | 502 | 500 | 2 | 2 |
| lot1/categories | 8 | 8 | 0 | 0 |
| lot1/produits | 80 | 80 | 0 | 0 |
| lot2/clients | 553 | 550 | 3 | 3 |
| lot2/categories | 9 | 9 | 0 | 0 |
| lot2/produits | 85 | 85 | 0 | 0 |
| lot2/ventes | 5000 | 5000 | 0 | 0 |

Aucun fichier de ventes dans le lot 1. Les volumes après dédoublonnage sont calculés en mémoire. Le script d’analyse ne charge aucune ligne métier dans PostgreSQL ; les chargements ETL sont documentés séparément.

Tous les fichiers sont en UTF-8, séparés par des virgules. Les colonnes suivent les quatre entités du dictionnaire OLTP, sans `date_traitement`. Les dates de naissance et de vente sont au format `YYYY-MM-DD` ; `updated_at` utilise `YYYY-MM-DD HH:MM:SS`, sans fuseau.

## Qualité constatée

- **lot1/clients** : manquants {'telephone': 10} ; formats invalides aucun ; champs avec espaces à normaliser 0 ; doublons métier conflictuels 0.
- **lot1/categories** : manquants aucun ; formats invalides aucun ; champs avec espaces à normaliser 0 ; doublons métier conflictuels 0.
- **lot1/produits** : manquants aucun ; formats invalides aucun ; champs avec espaces à normaliser 0 ; doublons métier conflictuels 0.
- **lot2/clients** : manquants {'telephone': 10} ; formats invalides aucun ; champs avec espaces à normaliser 0 ; doublons métier conflictuels 0.
- **lot2/categories** : manquants aucun ; formats invalides aucun ; champs avec espaces à normaliser 0 ; doublons métier conflictuels 0.
- **lot2/produits** : manquants aucun ; formats invalides aucun ; champs avec espaces à normaliser 0 ; doublons métier conflictuels 0.
- **lot2/ventes** : manquants aucun ; formats invalides aucun ; champs avec espaces à normaliser 0 ; doublons métier conflictuels 0.
- lot1 : 0 emails en majuscules ; 0 email dupliqué après normalisation et dédoublonnage des clés ; 37 codes postaux à zéro initial dans les lignes brutes.
- lot2 : 10 emails en majuscules ; 0 email dupliqué après normalisation et dédoublonnage des clés ; 39 codes postaux à zéro initial dans les lignes brutes.

Les doublons de clés clients sont des doublons exacts : aucun arbitrage entre valeurs métier contradictoires. Les valeurs de téléphone manquantes sont compatibles avec une colonne nullable. La vérification des emails est syntaxique, sans contrôle de délivrabilité.

Aucune clé étrangère absente : produits → catégories dans les deux lots, ventes → clients et produits dans le lot 2. Aucun prix ou quantité non positif, ni valeur monétaire nécessitant plus de deux décimales.

Prix lot 1 : ['10.43', '137.13'] ; prix lot 2 : ['9.9', '137.13'] ; montants : ['9.9', '548.52'] ; quantités : [1, 4].

Montants incohérents au-delà de 0,01 : **0**, calcul avec `Decimal` et le prix du produit du lot 2. Aucun changement de prix n’est constaté entre les lots.

## Comparaison métier

| Changement | Nombre |
|---|---:|
| nouveaux_clients | 50 |
| changements_adresse | 40 |
| corrections_noms | 5 |
| chevauchement_adresse_nom | 0 |
| nouvelles_categories | 1 |
| categories_renommees | 1 |
| nouveaux_produits | 5 |
| produits_recategorises | 10 |
| prix_modifies | 0 |

Les 40 déménagements modifient l’adresse ; 39 modifient également la ville et le code postal. Les cinq corrections portent sur le nom. Aucun autre attribut métier client ne change. Les deux ensembles sont disjoints.

| Entité | Présentation différente sans changement métier | Horodatage différent sans changement métier | Suppressions |
|---|---:|---:|---:|
| clients | 9 | 0 | 0 |
| categories | 0 | 0 | 0 |
| produits | 0 | 0 | 0 |

Les neuf différences de présentation sur les clients communs proviennent de la casse des emails. Le dixième email en majuscules appartient à un nouveau client.

## Dates et projections OLAP

Ventes du **2024-01-15** au **2025-10-30** : **655 jours** pour une dimension journalière continue, bornes incluses, sans ligne technique supplémentaire.

| Table future | Lot 1 | Lot 2 |
|---|---:|---:|
| dim_client | 500 | 595 |
| dim_produit | 80 | 95 |
| dim_categorie | 8 | 9 |
| fct_ventes | 0 | 5000 |

Projections avec historisation SCD2 des changements métier clients et produits, et mise à jour sans historique du libellé catégorie. Elles ne constituent pas une implémentation OLAP.

## Comparaison aux références

Aucun écart constaté.

## Reproduction

```bash
scripts/novashop analyse-sources
```

Le détail des colonnes, longueurs, anomalies, clés concernées et changements par champ est disponible dans `analyse_sources.json`. Les références sont comparées aux résultats calculés ; elles ne servent pas à produire les comptages.
