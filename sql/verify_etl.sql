SELECT 'clients' AS table_name, count(*) FROM clients
UNION ALL SELECT 'categories', count(*) FROM categories
UNION ALL SELECT 'produits', count(*) FROM produits
UNION ALL SELECT 'ventes', count(*) FROM ventes;
SELECT count(*) FILTER (WHERE telephone IS NULL) AS telephones_null,
       count(*) FILTER (WHERE code_postal LIKE '0%') AS codes_zero_initial,
       count(*) FILTER (WHERE email <> lower(email)) AS emails_non_normalises
FROM clients;
SELECT min(date_traitement), max(date_traitement) FROM clients;
