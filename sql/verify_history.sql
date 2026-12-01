BEGIN READ ONLY;
SELECT 'clients' AS dimension,count(*) AS versions,count(*) FILTER (WHERE est_courant) AS courantes,count(*) FILTER (WHERE NOT est_courant) AS historiques FROM marts.dim_client
UNION ALL SELECT 'produits',count(*),count(*) FILTER (WHERE est_courant),count(*) FILTER (WHERE NOT est_courant) FROM marts.dim_produit;
WITH pairs AS (
 SELECT old.*,new.adresse AS nouvelle_adresse,new.ville AS nouvelle_ville,new.code_postal AS nouveau_code,new.nom AS nouveau_nom,new.prenom AS nouveau_prenom
 FROM snapshots.snap_clients old JOIN snapshots.snap_clients new ON new.client_id=old.client_id AND new.dbt_valid_from=old.dbt_valid_to
)
SELECT count(*) FILTER (WHERE row(adresse,ville,code_postal) IS DISTINCT FROM row(nouvelle_adresse,nouvelle_ville,nouveau_code)) AS demenagements,
 count(*) FILTER (WHERE row(nom,prenom) IS DISTINCT FROM row(nouveau_nom,nouveau_prenom)) AS corrections_noms FROM pairs;
SELECT count(*) FILTER (WHERE old.categorie_id<>new.categorie_id) AS recategorisations,
 count(*) FILTER (WHERE old.prix<>new.prix) AS changements_prix
FROM snapshots.snap_produits old JOIN snapshots.snap_produits new ON new.produit_id=old.produit_id AND new.dbt_valid_from=old.dbt_valid_to;
SELECT count(*) AS ventes,count(DISTINCT vente_id) AS ids_uniques,sum(montant) AS somme_exacte FROM marts.fct_ventes;
SELECT count(*) AS differences_faits_staging FROM (
 (SELECT vente_id,quantite,montant FROM staging.ventes EXCEPT SELECT vente_id,quantite,montant FROM marts.fct_ventes)
 UNION ALL
 (SELECT vente_id,quantite,montant FROM marts.fct_ventes EXCEPT SELECT vente_id,quantite,montant FROM staging.ventes)
) differences;
SELECT count(*) AS orphelins FROM marts.fct_ventes f LEFT JOIN marts.dim_client c USING(client_sk) LEFT JOIN marts.dim_produit p USING(produit_sk) LEFT JOIN marts.dim_date d USING(date_id) WHERE c.client_sk IS NULL OR p.produit_sk IS NULL OR d.date_id IS NULL;
SELECT min(date_complete),max(date_complete),count(*) AS jours,
 (max(date_complete)-min(date_complete)+1)=count(*) AS calendrier_continu FROM marts.dim_date;
SELECT client_id,client_sk,nom,adresse,ville,code_postal,date_debut_validite,date_fin_validite,est_courant FROM marts.dim_client
WHERE client_id=(SELECT client_id FROM marts.dim_client GROUP BY client_id HAVING count(*)>1 ORDER BY client_id LIMIT 1) ORDER BY date_debut_validite;
SELECT produit_id,produit_sk,categorie_id,prix,date_debut_validite,date_fin_validite,est_courant FROM marts.dim_produit
WHERE produit_id=(SELECT produit_id FROM marts.dim_produit GROUP BY produit_id HAVING count(*)>1 ORDER BY produit_id LIMIT 1) ORDER BY date_debut_validite;
COMMIT;
