# Dictionnaire des données OLAP

Types relevés dans PostgreSQL ; clés et relations logiques portées par les tests dbt. Le fait possède aussi un index unique physique sur vente_id.

## dim_client

| Colonne | Type réel | Description |
|---|---|---|
| client_sk | text | Clé stable de version client, identifiant natif dbt_scd_id. |
| client_id | integer | Client concerné. |
| nom | text | Nom du client. |
| prenom | text | Prénom du client. |
| email | text | Adresse email ; aucune unicité imposée. |
| telephone | text | Téléphone facultatif ; conservation des zéros et séparateurs. |
| adresse | text | Adresse postale. |
| ville | text | Ville de résidence. |
| code_postal | text | Exactement cinq chiffres, zéros initiaux conservés. |
| date_naissance | date | Date ISO de naissance. |
| date_debut_validite | timestamp without time zone | Début de validité natif de la version dbt. |
| date_fin_validite | timestamp without time zone | Fin exclusive de validité ; NULL pour la version courante. |
| est_courant | boolean | Vrai si la fin de validité est NULL. |

## dim_produit

| Colonne | Type réel | Description |
|---|---|---|
| produit_sk | text | Clé stable de version produit, identifiant natif dbt_scd_id. |
| produit_id | integer | Produit vendu. |
| libelle | text | Libellé du produit. |
| prix | numeric(12,2) | Prix strictement positif. |
| categorie_id | integer | Catégorie du produit. |
| date_debut_validite | timestamp without time zone | Début de validité natif de la version dbt. |
| date_fin_validite | timestamp without time zone | Fin exclusive de validité ; NULL pour la version courante. |
| est_courant | boolean | Vrai si la fin de validité est NULL. |

## dim_categorie

| Colonne | Type réel | Description |
|---|---|---|
| categorie_id | integer | Identifiant de la catégorie. |
| libelle | text | Libellé actuel de la catégorie. |

## dim_date

| Colonne | Type réel | Description |
|---|---|---|
| date_id | integer | Identifiant du jour, entier YYYYMMDD ; relation vers dim_date. |
| date_complete | date | Jour du calendrier, bornes de vente incluses. |
| annee | integer | Année civile. |
| trimestre | integer | Trimestre civil, de 1 à 4. |
| mois | integer | Numéro de mois, de 1 à 12. |
| jour_semaine | integer | Jour ISO, lundi 1 à dimanche 7. |

## fct_ventes

| Colonne | Type réel | Description |
|---|---|---|
| vente_id | integer | Identifiant vente source. |
| client_sk | text | Clé stable de version client, identifiant natif dbt_scd_id. |
| produit_sk | text | Clé stable de version produit, identifiant natif dbt_scd_id. |
| date_id | integer | Identifiant du jour, entier YYYYMMDD ; relation vers dim_date. |
| quantite | integer | Quantité entière strictement positive. |
| montant | numeric(12,2) | Montant décimal exact validé dans ETL 1, conservé dans les faits existants. |

Le staging reprend le [dictionnaire OLTP](modele_oltp.md). Les colonnes techniques des snapshots sont décrites dans dbt/snapshots/schema.yml et la documentation dbt générée. Le [modèle OLAP](modele_olap.md) précise les granularités et stratégies.
