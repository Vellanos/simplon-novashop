BEGIN READ ONLY;
SELECT 'staging.clients' AS relation, count(*) AS lignes FROM staging.clients
UNION ALL SELECT 'staging.categories',count(*) FROM staging.categories
UNION ALL SELECT 'staging.produits',count(*) FROM staging.produits
UNION ALL SELECT 'staging.ventes',count(*) FROM staging.ventes
UNION ALL SELECT 'snapshots.snap_clients',count(*) FROM snapshots.snap_clients
UNION ALL SELECT 'snapshots.snap_produits',count(*) FROM snapshots.snap_produits
UNION ALL SELECT 'marts.dim_client',count(*) FROM marts.dim_client
UNION ALL SELECT 'marts.dim_produit',count(*) FROM marts.dim_produit
UNION ALL SELECT 'marts.dim_categorie',count(*) FROM marts.dim_categorie
UNION ALL SELECT 'marts.dim_date',count(*) FROM marts.dim_date
UNION ALL SELECT 'marts.fct_ventes',count(*) FROM marts.fct_ventes;
SELECT 'clients' AS dimension,count(*) FILTER (WHERE est_courant) AS courantes,count(*) FILTER (WHERE NOT est_courant) AS anciennes FROM marts.dim_client
UNION ALL SELECT 'produits',count(*) FILTER (WHERE est_courant),count(*) FILTER (WHERE NOT est_courant) FROM marts.dim_produit;
SELECT table_schema,table_name FROM information_schema.tables WHERE table_schema IN ('staging','snapshots','marts') ORDER BY 1,2;
COMMIT;
