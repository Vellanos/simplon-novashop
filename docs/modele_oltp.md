# Modèle relationnel OLTP

## Relations

```mermaid
erDiagram
    clients ||--o{ ventes : effectue
    categories ||--o{ produits : classe
    produits ||--o{ ventes : concerne
    clients {
        integer client_id PK
    }
    categories {
        integer categorie_id PK
    }
    produits {
        integer produit_id PK
        integer categorie_id FK
    }
    ventes {
        integer vente_id PK
        integer client_id FK
        integer produit_id FK
    }
```

## Dictionnaire des données

### clients

| Colonne | Type | Nullable | Clé | Description |
|---|---|---|---|---|
| client_id | INTEGER | Non | PK | Identifiant client fourni par la source. |
| nom | TEXT | Non | — | Nom du client. |
| prenom | TEXT | Non | — | Prénom du client. |
| email | TEXT | Non | — | Adresse email ; aucune unicité imposée. |
| telephone | TEXT | Oui | — | Téléphone facultatif ; conservation des zéros et séparateurs. |
| adresse | TEXT | Non | — | Adresse postale. |
| ville | TEXT | Non | — | Ville de résidence. |
| code_postal | TEXT | Non | — | Exactement cinq chiffres, zéros initiaux conservés. |
| date_naissance | DATE | Non | — | Date ISO de naissance. |
| updated_at | TIMESTAMP WITHOUT TIME ZONE | Non | — | Horodatage source conservé ; aucun fuseau fourni. |
| date_traitement | TIMESTAMP WITH TIME ZONE | Non | — | Horodatage réel du traitement ; défaut clock_timestamp(). |

### categories

| Colonne | Type | Nullable | Clé | Description |
|---|---|---|---|---|
| categorie_id | INTEGER | Non | PK | Identifiant catégorie source. |
| libelle | TEXT | Non | — | Libellé de la catégorie. |
| updated_at | TIMESTAMP WITHOUT TIME ZONE | Non | — | Horodatage source conservé ; aucun fuseau fourni. |
| date_traitement | TIMESTAMP WITH TIME ZONE | Non | — | Horodatage réel du traitement ; défaut clock_timestamp(). |

### produits

| Colonne | Type | Nullable | Clé | Description |
|---|---|---|---|---|
| produit_id | INTEGER | Non | PK | Identifiant produit source. |
| libelle | TEXT | Non | — | Libellé du produit. |
| categorie_id | INTEGER | Non | FK → categories | Catégorie du produit. |
| prix | NUMERIC(12,2) | Non | — | Prix strictement positif. |
| updated_at | TIMESTAMP WITHOUT TIME ZONE | Non | — | Horodatage source conservé ; aucun fuseau fourni. |
| date_traitement | TIMESTAMP WITH TIME ZONE | Non | — | Horodatage réel du traitement ; défaut clock_timestamp(). |

### ventes

| Colonne | Type | Nullable | Clé | Description |
|---|---|---|---|---|
| vente_id | INTEGER | Non | PK | Identifiant vente source. |
| date_vente | DATE | Non | — | Date ISO de la vente. |
| client_id | INTEGER | Non | FK → clients | Client concerné. |
| produit_id | INTEGER | Non | FK → produits | Produit vendu. |
| quantite | INTEGER | Non | — | Quantité entière strictement positive. |
| montant | NUMERIC(12,2) | Non | — | Montant de la vente ; cohérence contrôlée par ETL 1. |
| date_traitement | TIMESTAMP WITH TIME ZONE | Non | — | Horodatage réel du traitement ; défaut clock_timestamp(). |

## Choix de types et contraintes

Les identifiants observés sont entiers et tiennent dans INTEGER ; ils viennent des sources et ne sont pas générés par une séquence. Les valeurs sont contrôlées dans le rapport d’analyse. Aucun intervalle métier supplémentaire n’est imposé aux identifiants.

Les textes utilisent TEXT pour ne pas transformer une longueur maximale constatée en restriction métier arbitraire. Le code postal reste textuel avec un CHECK de cinq chiffres. Le téléphone est le seul champ nullable, conformément aux manquants constatés. Aucun champ email n’est déclaré unique.

Les prix et montants sont décimaux exacts NUMERIC(12,2), adaptés aux plages constatées et dotés d’une marge de capacité. Le prix et la quantité doivent être strictement positifs. Les validations de format email et de montant = quantité × prix sont traitées par ETL 1 ; aucune contrainte intertable de prix n’est créée.

Les dates sources sont des dates ISO sans heure. updated_at est un horodatage source sans fuseau : aucun fuseau n’est inventé. date_traitement est un instant réel avec fuseau, calculé par PostgreSQL à l’insertion si aucune valeur n’est fournie ; il n’utilise pas la date source.

Trois clés étrangères explicites protègent les relations. ON DELETE NO ACTION empêche les suppressions de parents référencés. Aucun effacement en cascade n’est activé. Les rôles et modèles analytiques sont décrits dans leurs documents spécialisés.

## Application et vérification

```bash
scripts/novashop oltp-schema
scripts/novashop oltp-test
scripts/novashop oltp-verify
```

Le DDL est exécuté dans une transaction avec le compte novashop_etl, propriétaire de la base OLTP. CREATE TABLE IF NOT EXISTS permet les relances sans suppression ni vidage. Il ne remplace pas une migration de schéma : les tests contrôlent que les tables existantes ont les types et contraintes attendus. Les scripts ne modifient pas les autres bases ni les services existants.

Les insertions de test sont annulées après chaque test. La relance est également testée avec des lignes présentes dans une transaction annulée. Les tests ne laissent aucune ligne de test ; les données métier déjà chargées sont conservées.

Les requêtes de sql/verify_oltp.sql consultent les effectifs, colonnes et contraintes dans une transaction en lecture seule.
