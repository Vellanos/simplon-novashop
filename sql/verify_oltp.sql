BEGIN READ ONLY;
SELECT 'clients' AS table_name, count(*) AS lignes FROM public.clients
UNION ALL SELECT 'categories', count(*) FROM public.categories
UNION ALL SELECT 'produits', count(*) FROM public.produits
UNION ALL SELECT 'ventes', count(*) FROM public.ventes;
SELECT table_name, column_name, data_type, is_nullable, numeric_precision, numeric_scale, column_default
FROM information_schema.columns
WHERE table_schema='public' AND table_name IN ('clients','categories','produits','ventes')
ORDER BY table_name, ordinal_position;
SELECT rel.relname AS table_name, c.conname, c.contype, pg_get_constraintdef(c.oid) AS definition
FROM pg_constraint c
JOIN pg_class rel ON rel.oid=c.conrelid
JOIN pg_namespace n ON n.oid=rel.relnamespace
WHERE n.nspname='public' AND rel.relname IN ('clients','categories','produits','ventes')
ORDER BY rel.relname,c.conname;
COMMIT;
