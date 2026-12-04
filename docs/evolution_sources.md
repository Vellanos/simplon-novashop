# Adapter le pipeline à une évolution des sources

## Comportement actuel

Le lecteur impose exactement les noms et l’ordre de COLUMNS dans src/etl.py. Il contrôle aussi la largeur de chaque ligne CSV avant pandas. Une colonne ajoutée, supprimée, renommée ou réordonnée provoque une erreur de fichier, pas une adaptation silencieuse. Les formats de valeur sont contrôlés par transform ; les valeurs invalides sont rejetées individuellement lors du chargement.

La détection Airflow réutilise cette lecture stricte avant de marquer un nouveau lot en attente. Un lot déjà sélectionné ou validé est protégé par ses empreintes : ne pas remplacer son contenu pour contourner une erreur. Les sept CSV originaux et leurs empreintes restent inchangés.

## Procédure commune proposée

1. Décrire le nouveau contrat : version, en-têtes, ordre, types, nullabilité, règles et date d’application ; obtenir l’accord du référent source/métier.
2. Créer uniquement des fixtures temporaires ou de test. Ne pas fabriquer un troisième lot métier et ne pas modifier les originaux.
3. Examiner ETL, OLTP, staging, check_cols des snapshots, dimensions, faits, tests, dictionnaires et YAML. Définir les effets attendus sur les versions et indicateurs.
4. Concevoir une migration explicite, testée en base isolée. Les CREATE TABLE IF NOT EXISTS d’initialisation ne migrent pas des tables existantes. Aucun mécanisme générique de migration n’est installé.
5. Tester transformations, erreurs, relations et deux relances. Vérifier clés, anciennes versions, faits immuables et sommes ; générer le lineage.
6. Faire valider les modifications, sauvegarder et tester la restauration avant une intervention réelle. Déployer dans l’ordre compatible, puis traiter un lot autorisé. Les commandes et secrets restent soumis au contrôle Git.

| Évolution | Impacts à traiter et contrôles |
|---|---|
| Ajout de colonne | Mettre à jour COLUMNS et la transformation ; créer/migrer le type OLTP et staging ; revoir nullabilité, chargement et dictionnaires. Si la colonne est métier et historisée, décider explicitement de check_cols. Ajouter les descriptions/types YAML et tests correspondants. |
| Suppression ou renommage obligatoire | Le contrat courant bloque le fichier. Décider d’une compatibilité temporaire explicite ou d’une nouvelle version de contrat ; migrer les références SQL, FK et modèles concernés. Ne pas remplacer un nom de colonne dans un CSV validé. |
| Modification de type | Définir conversion, valeurs non convertibles, bornes et précision ; tester la migration sur copies isolées. Préserver codes postaux et téléphones textuels, décimaux monétaires et sémantique des fuseaux. Vérifier les types physiques des snapshots existants avant changement. |
| Nouvelle validation | Ajouter une règle ciblée et un motif compréhensible ; tester valeurs limites, rejets, compteurs et transaction. Expliquer l’effet sur le taux de rejet sans reclasser arbitrairement l’historique. |
| Nouvelle colonne ou règle SCD2 | Distinguer métier et métadonnée technique ; définir si le changement doit créer une version. Tester une seule modification métier, une modification technique et une relance identique. Ne pas modifier artificiellement dbt_valid_from/to ou recalculer les anciennes clés. |
| Changement de dimension utilisée par les faits | Préserver les client_sk/produit_sk des ventes déjà insérées ; une nouvelle vente utilise la version courante au chargement. Vérifier relations, couverture et index unique vente_id. |

## Contrôles ciblés disponibles

```bash
.venv/bin/python -m pytest tests/test_source_structure.py -q
```

Les tests utilisent des fichiers temporaires, sans base ni journal opérationnel. Ils couvrent ajout, suppression, renommage, réordonnancement et type de valeur invalide. Les tests existants de fichier absent/structure invalide et de transaction annulée restent dans tests/test_etl.py ; les scénarios d’historisation isolés restent dans tests/test_warehouse.py.

Les [dictionnaires](dictionnaire_olap.md), [modèles OLTP](modele_oltp.md), [OLAP](modele_olap.md) et [preuves d’historisation](validation_historisation.md) constituent le référentiel à maintenir. Une règle de suppression RGPD exigerait également la procédure spécifique décrite dans [rgpd.md](rgpd.md).
